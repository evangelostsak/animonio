import hashlib
import tempfile
import unittest
from pathlib import Path

from animonio.pipeline.cache import (
    Stamp,
    contents,
    digest,
    fresh,
    key,
    read_stamp,
    stamp_path,
    tree,
    write_stamp,
)

KEY_OF_EMPTY = "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class CacheTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name)

    def put(self, relative: str, data: bytes) -> Path:
        path = self.work / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class DigestTest(CacheTest):
    def test_a_file_digest_is_its_sha_256_and_a_missing_file_has_none(self) -> None:
        self.assertEqual(digest(self.put("a.wav", b"take")), sha(b"take"))
        self.assertIsNone(digest(self.work / "missing.wav"))
        self.assertIsNone(digest(self.work))

    def test_a_tree_lists_every_file_by_its_relative_path_without_renderer_state(self) -> None:
        self.put("composition/index.html", b"page")
        self.put("composition/assets/paper.svg", b"paper")
        self.put("composition/.hyperframes/lock", b"state")
        self.put("composition/assets/.hyperframes", b"a file, not the state folder")
        self.assertEqual(
            tree(self.work / "composition"),
            {
                "assets/.hyperframes": sha(b"a file, not the state folder"),
                "assets/paper.svg": sha(b"paper"),
                "index.html": sha(b"page"),
            },
        )
        self.assertEqual(
            list(tree(self.work / "composition")), sorted(tree(self.work / "composition"))
        )
        self.assertEqual(tree(self.work / "missing"), {})

    def test_contents_expand_folders_and_keep_missing_files(self) -> None:
        self.put("cues/l01.json", b"cues")
        self.put("mix.wav", b"mix")
        self.assertEqual(
            contents(self.work, [self.work / "mix.wav", self.work / "cues", self.work / "x.wav"]),
            {"mix.wav": sha(b"mix"), "cues/l01.json": sha(b"cues"), "x.wav": None},
        )


class KeyTest(unittest.TestCase):
    def test_the_key_is_the_sha_256_of_the_sorted_json_material(self) -> None:
        self.assertEqual(key({}), KEY_OF_EMPTY)
        self.assertEqual(key({"b": 1, "a": [2]}), sha(b'{"a": [2], "b": 1}'))
        self.assertEqual(key({"a": [2], "b": 1}), key({"b": 1, "a": [2]}))


class StampTest(CacheTest):
    stamp = Stamp(
        key="k", outputs={"mix.wav": "d", "x": None}, summary=["s"], warnings=["w"], failures=["f"]
    )

    def test_a_stamp_lives_in_the_stages_folder_and_reads_back(self) -> None:
        path = stamp_path(self.work, "lip-sync")
        self.assertEqual(path, self.work / "stages" / "lip-sync.json")
        write_stamp(path, self.stamp)
        self.assertEqual(read_stamp(path), self.stamp)
        self.assertEqual(
            path.read_text(encoding="utf-8"), self.stamp.model_dump_json(indent=2) + "\n"
        )

    def test_a_missing_or_broken_stamp_reads_as_none(self) -> None:
        path = stamp_path(self.work, "speak")
        self.assertIsNone(read_stamp(path))
        write_stamp(path, self.stamp)
        path.write_text('{"key": "k"}', encoding="utf-8")
        self.assertIsNone(read_stamp(path))

    def test_a_stage_is_fresh_only_with_its_key_and_unchanged_outputs(self) -> None:
        output = self.put("mix.wav", b"mix")
        stamp = self.stamp.model_copy(update={"outputs": {"mix.wav": sha(b"mix")}})
        self.assertTrue(fresh(stamp, "k", self.work, [output]))
        self.assertFalse(fresh(None, "k", self.work, [output]))
        self.assertFalse(fresh(stamp, "other", self.work, [output]))
        output.write_bytes(b"edited")
        self.assertFalse(fresh(stamp, "k", self.work, [output]))
        output.unlink()
        self.assertFalse(fresh(stamp, "k", self.work, [output]))
