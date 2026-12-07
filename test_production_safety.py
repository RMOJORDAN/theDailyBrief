"""Offline regression tests for automatic production; no paid requests."""
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import brief
import infra


class ProductionSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p = patch.object(brief, "OUT", pathlib.Path(self.temp.name))
        p.start()
        self.addCleanup(p.stop)
        self.day = "2026-12-09"

    def test_publication_requires_matching_enclosure(self):
        public = brief.OUT / "public"
        (public / "episodes").mkdir(parents=True)
        audio = public / "episodes" / f"{self.day}-123.mp3"
        audio.write_bytes(b"abc")
        self.assertFalse(brief._is_published(self.day))
        brief._atomic_write(public / "feed.xml", (
            f'<rss><channel><item><guid>{self.day}</guid>'
            f'<enclosure url="https://example.org/{audio.name}" length="3"/>'
            '</item></channel></rss>'
        ).encode())
        self.assertTrue(brief._is_published(self.day))
        audio.write_bytes(b"a")
        self.assertFalse(brief._is_published(self.day))

    def test_production_lock(self):
        with brief._production_lock():
            with self.assertRaises(SystemExit):
                with brief._production_lock():
                    self.fail("second production acquired lock")

    def test_failed_publish_reuses_audio_and_ambiguous_attempt_blocks(self):
        folder = brief.day_dir(self.day)
        queued = folder / "queued.json"
        queued.write_text("{}")

        def voice(day):
            (folder / "episode.mp3").write_bytes(b"audio")

        with patch.object(brief, "take_script", return_value=queued), \
             patch.object(brief, "check"), \
             patch.object(infra, "ensure_serving"), \
             patch.object(infra, "notify"), \
             patch.object(brief, "speak_auto", side_effect=voice) as engine, \
             patch.object(brief, "publish", side_effect=RuntimeError("simulated publication failure")):
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    brief.produce(self.day)
            engine.assert_called_once()
            (folder / "production-state.json").write_text('{"stage":"voicing"}')
            with self.assertRaises(SystemExit):
                brief.produce(self.day)
            engine.assert_called_once()


if __name__ == "__main__":
    unittest.main()
