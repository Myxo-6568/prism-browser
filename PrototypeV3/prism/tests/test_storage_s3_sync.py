"""Tests for SQLite storage review fixes and AWS S3 prefix sync/reconciliation."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PACKAGE_PARENT = Path(__file__).resolve().parents[2]
if str(PACKAGE_PARENT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_PARENT))

from prism.storage import (  # noqa: E402
    Database,
    LibraryRepository,
    S3StorageConfig,
    S3StorageSync,
    SpectrumRepository,
    load_temp_username,
    save_temp_username,
)
from prism.storage.s3_sync import main as s3_sync_main  # noqa: E402
from prism.ui.sync_dialog import SyncDialog, SyncWorker  # noqa: E402


class FakePaginator:
    """Minimal paginator emulating boto3's list_objects_v2 paginator."""

    def __init__(self, fake_s3: FakeS3Client):
        self.fake_s3 = fake_s3

    def paginate(self, Bucket: str, Prefix: str = ""):
        contents = []
        bucket_data = self.fake_s3.buckets.get(Bucket, {})
        for key in sorted(bucket_data):
            if key.startswith(Prefix):
                obj = bucket_data[key]
                contents.append(
                    {
                        "Key": key,
                        "ETag": f'"{obj["etag"]}"',
                        "Size": len(obj["body"]),
                    }
                )
        yield {"Contents": contents}


class FakeS3Client:
    """In-memory S3 client compatible with S3StorageSync calls."""

    def __init__(self):
        self.buckets: dict[str, dict[str, dict[str, object]]] = {}
        self.put_calls: list[str] = []
        self.get_calls: list[str] = []
        self.head_calls: list[str] = []
        self.delete_calls: list[str] = []

    def get_paginator(self, operation_name: str):
        assert operation_name == "list_objects_v2"
        return FakePaginator(self)

    def put_object(
        self,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str = "application/octet-stream",
        Metadata: dict[str, str] | None = None,
    ):
        self.put_calls.append(Key)
        etag = hashlib.md5(Body).hexdigest()
        self.buckets.setdefault(Bucket, {})[Key] = {
            "body": bytes(Body),
            "etag": etag,
            "content_type": ContentType,
            "metadata": dict(Metadata or {}),
        }
        return {"ETag": f'"{etag}"'}

    def head_object(self, Bucket: str, Key: str):
        self.head_calls.append(Key)
        obj = self.buckets[Bucket][Key]
        return {
            "ETag": f'"{obj["etag"]}"',
            "Metadata": dict(obj["metadata"]),
            "ContentLength": len(obj["body"]),
        }

    def get_object(self, Bucket: str, Key: str):
        self.get_calls.append(Key)
        obj = self.buckets[Bucket][Key]
        return {
            "Body": io.BytesIO(obj["body"]),
            "ETag": f'"{obj["etag"]}"',
            "Metadata": dict(obj["metadata"]),
        }

    def delete_object(self, Bucket: str, Key: str):
        self.delete_calls.append(Key)
        self.buckets.get(Bucket, {}).pop(Key, None)
        return {}


class StorageS3SyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.s3 = FakeS3Client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _make_sync(
        self,
        name: str = "device_a",
        user_id: str = "user-123",
        bucket: str = "prism-backup-bucket",
    ) -> tuple[Database, LibraryRepository, SpectrumRepository, S3StorageSync, Path]:
        app_dir = self.root / name
        app_dir.mkdir(parents=True, exist_ok=True)
        db = Database(app_dir / "prism.sqlite3")
        library = LibraryRepository(db)
        spectrums = SpectrumRepository(db)
        config = S3StorageConfig(
            user_id=user_id,
            bucket=bucket,
            region="us-east-1",
        )
        syncer = S3StorageSync(
            database=db,
            config=config,
            app_data_dir=app_dir,
            s3_client=self.s3,
        )
        return db, library, spectrums, syncer, app_dir

    def test_v1_to_v2_migration_backfills_sync_ids(self) -> None:
        db_path = self.root / "legacy_v1.sqlite3"
        conn = sqlite3.connect(db_path)
        conn.execute(
            "CREATE TABLE schema_version (id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL)"
        )
        conn.execute("INSERT INTO schema_version (id, version) VALUES (1, 1)")
        Database._apply_migration_v1(conn)
        conn.execute(
            "INSERT INTO distillations (title, mode, markdown, html) VALUES ('T', 'summary', '# Hi', '<h1>Hi</h1>')"
        )
        conn.execute("INSERT INTO spectrums (title, source_url) VALUES ('S', 'https://example.com')")
        conn.execute(
            "INSERT INTO spectrum_blocks (spectrum_id, position, kind, content) VALUES (1, 0, 'text', 'hello')"
        )
        conn.execute(
            "INSERT INTO chat_messages (spectrum_id, role, content) VALUES (1, 'user', 'question')"
        )
        conn.execute("INSERT INTO settings (key, value) VALUES ('theme', 'dark')")
        conn.commit()
        conn.close()

        db = Database(db_path)
        with db.connect() as check:
            version = check.execute("SELECT version FROM schema_version WHERE id = 1").fetchone()[0]
            self.assertEqual(version, 2)
            for table in ("distillations", "spectrums", "spectrum_blocks", "chat_messages"):
                sync_id = check.execute(f"SELECT sync_id FROM {table}").fetchone()[0]
                self.assertTrue(sync_id and len(sync_id) >= 16)
            tables = {
                row[0]
                for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            self.assertTrue(
                {"sync_manifest", "sync_tombstones", "synced_files", "sync_diff_log"}.issubset(
                    tables
                )
            )
        check.close()

    def test_env_config_loading_and_user_id_validation(self) -> None:
        env_file = self.root / ".env"
        env_file.write_text(
            "USERNUMBER=should_ignore\nAWS_S3_BUCKET=my-bucket\nAWS_REGION=ap-south-1\n",
            encoding="utf-8",
        )
        username_file = self.root / "temp_username.txt"

        # Without a saved temp username, .env USERNUMBER must not be used.
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ValueError):
                S3StorageConfig.from_env(env_file=env_file, username_file=username_file)

        save_temp_username("alice_42", username_file=username_file)
        self.assertEqual(username_file.read_text(encoding="utf-8"), "alice_42")
        self.assertEqual(load_temp_username(username_file), "alice_42")

        with patch.dict("os.environ", {}, clear=True):
            cfg = S3StorageConfig.from_env(
                env_file=env_file, username_file=username_file
            )
            self.assertEqual(cfg.user_id, "alice_42")
            self.assertEqual(cfg.bucket, "my-bucket")
            self.assertEqual(cfg.region, "ap-south-1")
            self.assertEqual(cfg.user_prefix, "alice_42")

        default_env = self.root / "defaults.env"
        default_env.write_text("aws_default_region=ap-south-1\n", encoding="utf-8")
        save_temp_username("bob_99", username_file=username_file)
        with patch.dict("os.environ", {}, clear=True):
            cfg_default = S3StorageConfig.from_env(
                env_file=default_env, username_file=username_file
            )
            self.assertEqual(cfg_default.user_id, "bob_99")
            self.assertEqual(cfg_default.bucket, "phalguna-01")
            self.assertEqual(cfg_default.region, "ap-south-1")

        with self.assertRaises(ValueError):
            save_temp_username("../escape", username_file=username_file)

    def test_push_compare_pull_and_user_prefix_isolation(self) -> None:
        _db_a, lib_a, spec_a, sync_a, dir_a = self._make_sync("device_a", user_id="user_alpha")

        img_dir = dir_a / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        img_path = img_dir / "spectrum-test.png"
        img_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-png-bytes")
        bg_path = img_dir / "home-background.jpg"
        bg_path.write_bytes(b"\xff\xd8\xff\xe0fake-jpg")

        lib_a.save_distillation(
            title="Python S3 Notes",
            mode="summary",
            markdown="# Summary\nWorks",
            html="<h1>Summary</h1><p>Works</p>",
            sources=[{"url": "https://example.com/a", "title": "Example A"}],
        )
        lib_a.set_setting("theme", "dark")
        lib_a.set_setting("home_background", str(bg_path))

        spec_id = spec_a.save_spectrum(
            None,
            "Research Note",
            "https://example.com/spec",
            [
                {"kind": "heading", "content": "Intro", "source_url": "https://example.com/spec"},
                {"kind": "image", "content": str(img_path), "source_url": ""},
            ],
        )
        record = spec_a.get_spectrum(spec_id)
        assert record is not None
        spec_a.save_annotations(
            spec_id,
            [
                {
                    "block_id": record.blocks[0].id,
                    "type": "highlight",
                    "start": 0,
                    "end": 5,
                    "quote": "Intro",
                    "color": "#ffee55",
                }
            ],
        )
        spec_a.save_chat_message(spec_id, "user", "Explain this image", [str(img_path)])

        push_report = sync_a.push()
        self.assertEqual(push_report.pushed_to_s3, 6)
        bucket_keys = list(self.s3.buckets["prism-backup-bucket"].keys())
        self.assertTrue(all(k.startswith("user_alpha/") for k in bucket_keys))

        second_push = sync_a.push()
        self.assertEqual(second_push.pushed_to_s3, 0)
        self.assertEqual(second_push.in_sync_count, 6)

        _db_other, _lib_other, _spec_other, sync_other, _dir_other = self._make_sync(
            "device_other", user_id="user_beta"
        )
        self.assertEqual(len(sync_other.compare().diffs), 0)

        db_b, lib_b, spec_b, sync_b, dir_b = self._make_sync("device_b", user_id="user_alpha")
        compare_report = sync_b.compare()
        self.assertEqual(len(compare_report.diffs), 6)
        self.assertTrue(all(d.diff_kind == "remote_only" for d in compare_report.diffs))

        sync_report = sync_b.sync()
        self.assertEqual(sync_report.pulled_to_sqlite, 4)
        self.assertEqual(sync_report.pulled_files, 2)

        distills = lib_b.search_distillations()
        self.assertEqual(len(distills), 1)
        self.assertEqual(distills[0].title, "Python S3 Notes")
        self.assertEqual(distills[0].source_url, "https://example.com/a")

        self.assertEqual(lib_b.get_setting("theme"), "dark")
        expected_bg_b = dir_b / "images" / "home-background.jpg"
        self.assertTrue(expected_bg_b.is_file())
        self.assertEqual(Path(lib_b.get_setting("home_background")).resolve(), expected_bg_b.resolve())

        specs_b = spec_b.list_spectrums()
        self.assertEqual(len(specs_b), 1)
        self.assertEqual(specs_b[0].blocks[1].content, str((dir_b / "images" / "spectrum-test.png").resolve()))
        self.assertTrue((dir_b / "images" / "spectrum-test.png").is_file())
        anns_b = spec_b.get_annotations(specs_b[0].id)
        self.assertEqual(len(anns_b), 1)
        self.assertEqual(anns_b[0]["block_id"], specs_b[0].blocks[0].id)
        chats_b = spec_b.list_chat_messages(specs_b[0].id)
        self.assertEqual(len(chats_b), 1)
        self.assertEqual(chats_b[0].image_paths, [str((dir_b / "images" / "spectrum-test.png").resolve())])

        self.assertEqual(len(lib_b.list_synced_files()), 2)
        self.assertGreaterEqual(len(lib_b.list_sync_diffs()), 6)
        self.assertEqual(len(sync_b.compare().diffs), 0)

    def test_remote_s3_changes_and_local_deletions_sync(self) -> None:
        _db, lib, spec, syncer, app_dir = self._make_sync("device_del", user_id="user_del")
        img_dir = app_dir / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        img_file = img_dir / "temp.png"
        img_file.write_bytes(b"original-image")

        dist_id = lib.save_distillation("Old Title", "summary", "md", "<p>md</p>", [])
        spec_id = spec.save_spectrum(None, "Spec 1", "", [])
        lib.set_setting("accent", "violet")

        syncer.push()
        bucket = self.s3.buckets["prism-backup-bucket"]
        self.assertEqual(len(bucket), 4)

        dist_key = next(k for k in bucket if "/data/distillations/" in k)
        remote_payload = json.loads(bucket[dist_key]["body"].decode("utf-8"))
        remote_payload["title"] = "Updated From S3"
        self.s3.put_object(
            Bucket="prism-backup-bucket",
            Key=dist_key,
            Body=json.dumps(remote_payload).encode("utf-8"),
        )
        self.s3.put_object(
            Bucket="prism-backup-bucket",
            Key="user_del/files/images/from_cloud.txt",
            Body=b"cloud-created-file",
            Metadata={},
        )

        self.assertTrue(spec.delete_spectrum(spec_id))
        self.assertTrue(lib.delete_setting("accent"))
        img_file.unlink()

        report = syncer.sync()
        self.assertEqual(report.pulled_to_sqlite, 1)
        self.assertEqual(report.pulled_files, 1)
        self.assertEqual(report.deleted_from_s3, 3)

        self.assertEqual(lib.get_distillation(dist_id).title, "Updated From S3")
        self.assertEqual((img_dir / "from_cloud.txt").read_bytes(), b"cloud-created-file")

        remaining_keys = set(bucket.keys())
        self.assertEqual(
            remaining_keys,
            {dist_key, "user_del/files/images/from_cloud.txt"},
        )

    def test_unsafe_s3_path_traversal_is_ignored(self) -> None:
        _db, _lib, _spec, syncer, app_dir = self._make_sync("device_sec", user_id="sec_user")
        self.s3.put_object(
            Bucket="prism-backup-bucket",
            Key="sec_user/files/../../outside.txt",
            Body=b"malicious",
        )
        report = syncer.sync()
        self.assertEqual(report.pulled_files, 0)
        self.assertFalse((self.root / "outside.txt").exists())
        self.assertFalse((app_dir.parent / "outside.txt").exists())

    def test_cli_entry_point_and_help(self) -> None:
        env_file = self.root / "cli.env"
        env_file.write_text("AWS_S3_BUCKET=cli-bucket\n", encoding="utf-8")
        username_file = self.root / "cli_username.txt"
        db_path = self.root / "cli_app" / "prism.sqlite3"
        db = Database(db_path)
        LibraryRepository(db).set_setting("theme", "light")

        stdout_buf = io.StringIO()
        with (
            patch.dict("os.environ", {}, clear=True),
            patch("prism.storage.s3_sync.S3StorageConfig.create_client", return_value=self.s3),
            patch("sys.stdout", stdout_buf),
        ):
            exit_code = s3_sync_main(
                [
                    "push",
                    "--env-file",
                    str(env_file),
                    "--db-path",
                    str(db_path),
                    "--username",
                    "cli_user",
                    "--username-file",
                    str(username_file),
                    "--json",
                ]
            )
        self.assertEqual(exit_code, 0)
        self.assertEqual(username_file.read_text(encoding="utf-8"), "cli_user")
        parsed = json.loads(stdout_buf.getvalue())
        self.assertEqual(parsed["usernumber"], "cli_user")
        self.assertEqual(parsed["pushed_to_s3"], 1)
        self.assertTrue(
            any(k.startswith("cli_user/data/settings/") for k in self.s3.buckets["cli-bucket"])
        )

        # Subsequent command reads username from the temporary text file automatically.
        stdout_buf2 = io.StringIO()
        with (
            patch.dict("os.environ", {}, clear=True),
            patch("prism.storage.s3_sync.S3StorageConfig.create_client", return_value=self.s3),
            patch("sys.stdout", stdout_buf2),
        ):
            exit_code2 = s3_sync_main(
                [
                    "compare",
                    "--env-file",
                    str(env_file),
                    "--db-path",
                    str(db_path),
                    "--username-file",
                    str(username_file),
                    "--json",
                ]
            )
        self.assertEqual(exit_code2, 0)
        self.assertEqual(json.loads(stdout_buf2.getvalue())["usernumber"], "cli_user")

        for script_path in (
            Path(__file__).resolve().parents[1] / "s3_sync.py",
            Path(__file__).resolve().parents[1] / "storage" / "s3_sync.py",
        ):
            proc = subprocess.run(
                [sys.executable, str(script_path), "--help"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("--username", proc.stdout)

    def test_sync_worker_and_dialog_integration(self) -> None:
        from PyQt6.QtCore import QThreadPool
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        assert app is not None

        _db_a, lib_a, spec_a, sync_a, _dir_a = self._make_sync("ui_dev_a", user_id="alice")
        lib_a.set_setting("theme", "dark")
        spec_a.save_spectrum(None, "Cloud Note", "https://example.com", [])
        sync_a.push()

        db_b, lib_b, _spec_b, _sync_b, _dir_b = self._make_sync("ui_dev_b", user_id="alice")
        username_file = self.root / "dialog_username.txt"

        with (
            patch.dict(
                "os.environ",
                {"AWS_S3_BUCKET": "prism-backup-bucket"},
                clear=True,
            ),
            patch("prism.storage.s3_sync.S3StorageConfig.create_client", return_value=self.s3),
        ):
            pool = QThreadPool()
            dialog = SyncDialog(lib_b, thread_pool=pool, username_file=username_file)
            self.assertEqual(dialog.username_input.text(), "")
            self.assertFalse(hasattr(dialog, "region_label"))
            self.assertFalse(hasattr(dialog, "bucket_input"))
            self.assertFalse(hasattr(dialog, "diff_table"))
            self.assertFalse(hasattr(dialog, "history_table"))
            self.assertFalse(hasattr(dialog, "compare_button"))
            self.assertEqual(dialog.local_count_label.text(), "0 items")

            updated_events: list[bool] = []
            dialog.dataUpdated.connect(lambda: updated_events.append(True))

            # User enters username in dialog and pulls from cloud; saved temporarily in text file.
            dialog.username_input.setText("alice")
            dialog._start_action("pull")
            pool.waitForDone(5000)
            app.processEvents()

            self.assertEqual(username_file.read_text(encoding="utf-8"), "alice")
            self.assertEqual(len(updated_events), 1)
            self.assertEqual(lib_b.get_setting("theme"), "dark")
            self.assertEqual(dialog.local_count_label.text(), "2 items")
            self.assertEqual(dialog.cloud_count_label.text(), "2 items")
            self.assertIn("Cloud Note", dialog.cloud_list.item(1).text())
            self.assertIn("Pulled 2 items from the cloud.", dialog.status_label.text())
            self.assertNotIn("ap-south-1", dialog.status_label.text())
            self.assertNotIn("s3://", dialog.status_label.text())
            dialog.close()


if __name__ == "__main__":
    unittest.main()
