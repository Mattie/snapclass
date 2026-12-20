from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json

import pytest

from snapclass import Stash, snapclass, formatters
from snapclass.formatters import TERSEFormatter, TypedTextFormatter, YAMLFormatter


def test_json_format_round_trips(tmp_path):
    @snapclass("{self.name}.json", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int

    Config("sample", 42).snapshot.save()
    data = json.loads((tmp_path / "sample.json").read_text(encoding="utf-8"))
    assert data == {"value": 42}
    assert Config.snapshots.get("sample").value == 42


def test_json5_format_round_trips_with_comments(tmp_path):
    @snapclass("{self.name}.json5", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int = 0
        label: str = ""

    (tmp_path / "sample.json5").write_text(
        "{\n  // authored config\n  value: 42,\n  label: 'hello',\n}\n",
        encoding="utf-8",
    )

    loaded = Config.snapshots.get("sample")
    assert loaded.value == 42
    assert loaded.label == "hello"

    loaded.label = "updated"
    loaded.snapshot.save()
    assert Config.snapshots.get("sample").label == "updated"


def test_toml_format_round_trips(tmp_path):
    @snapclass("{self.name}.toml", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int

    Config("sample", 42).snapshot.save()
    text = (tmp_path / "sample.toml").read_text(encoding="utf-8")
    assert "value = 42" in text
    assert Config.snapshots.get("sample").value == 42


def test_toml_enum_values_round_trip(tmp_path):
    class FileOutputType(Enum):
        IN_MESSAGE = 1
        FILESYSTEM = 2

    @snapclass("{self.name}.toml", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        path_type: FileOutputType = FileOutputType.IN_MESSAGE

    config = Config("sample")
    config.path_type = FileOutputType.FILESYSTEM
    config.snapshot.save()

    path = tmp_path / "sample.toml"
    assert path.read_text(encoding="utf-8") == "path_type = 2\n"

    path.write_text("path_type = 1\n", encoding="utf-8")
    assert Config.snapshots.get("sample").path_type is FileOutputType.IN_MESSAGE


def test_terse_format_round_trips_nested_values(tmp_path):
    @snapclass
    class Style:
        voice: str
        temperature: float

    @snapclass("{self.slug}.terse", stash=Stash(tmp_path), manual=True, defaults=True)
    class Article:
        slug: str
        title: str
        style: Style
        tags: list[str]
        active: bool = True
        subtitle: str | None = None

    Article(
        "dusk-court",
        "Dusk Court",
        Style("warm", 0.4),
        ["myth", "prompt"],
    ).snapshot.save()

    path = tmp_path / "dusk-court.terse"
    assert path.read_text(encoding="utf-8") == (
        'title: "Dusk Court"\n'
        "style: {voice:warm temperature:0.4}\n"
        "tags: [myth prompt]\n"
        "active: T\n"
        "subtitle: ~\n"
    )

    loaded = Article.snapshots.get("dusk-court")

    assert loaded.title == "Dusk Court"
    assert loaded.style == Style("warm", 0.4)
    assert loaded.tags == ["myth", "prompt"]
    assert loaded.active is True
    assert loaded.subtitle is None


def test_terse_schema_array_and_comments_round_trip(tmp_path):
    data = {
        "users": [
            {"id": 1, "name": "Alice Smith", "active": True},
            {"id": 2, "name": "Bob Lee", "active": False},
        ],
        "total": 2,
    }

    text = formatters.serialize(data, ".terse")

    assert text == (
        "users:\n"
        "  #[id name active]\n"
        '    1 "Alice Smith" T\n'
        '    2 "Bob Lee" F\n'
        "total: 2\n"
    )

    path = tmp_path / "users.terse"
    path.write_text("// generated fixture\n" + text, encoding="utf-8")
    assert formatters.deserialize(path, ".terse") == data


def test_terse_nested_schema_array_round_trips():
    data = {
        "article": {
            "version_history": [
                {"timestamp": "2026-07-02T22:43:59", "title": "Trust"},
                {"timestamp": "2026-07-03T01:09:05", "title": "Strahd"},
            ],
        },
    }

    text = TERSEFormatter.dumps(data)

    assert TERSEFormatter.loads(text) == data


def test_terse_snapshot_text_setter_loads_document(tmp_path):
    @snapclass("{self.name}.terse", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int = 0
        enabled: bool = False

    config = Config("sample")
    config.snapshot.text = "value: 42\nenabled: T\n"

    assert config.value == 42
    assert config.enabled is True


def test_terse_non_mapping_file_loads_as_empty_data_for_defaults(tmp_path):
    @snapclass("{self.name}.terse", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int = 7

    (tmp_path / "sample.terse").write_text("[1 2 3]\n", encoding="utf-8")

    assert Config.snapshots.get("sample").value == 7


def test_terse_rejects_invalid_values():
    with pytest.raises(ValueError, match="non-finite"):
        formatters.serialize({"value": float("inf")}, ".terse")

    with pytest.raises(ValueError, match="keys must be strings"):
        formatters.serialize({1: "one"}, ".terse")

    with pytest.raises(ValueError, match="Duplicate"):
        TERSEFormatter.loads("value: 1\nvalue: 2\n")


def test_no_extension_files_default_to_yaml(tmp_path):
    @snapclass("{self.name}", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int = 0

    (tmp_path / "sample").write_text("value: '42'\n", encoding="utf-8")

    loaded = Config.snapshots.get("sample")
    assert loaded.value == 42

    loaded.value = 43
    loaded.snapshot.save()
    assert YAMLFormatter.loads((tmp_path / "sample").read_text(encoding="utf-8")) == {"value": 43}


def test_yaml_formatter_uses_readable_sequence_indentation():
    assert formatters.serialize({"key": "value", "items": [1, "a", None]}, ".yaml") == (
        "key: value\n"
        "items:\n"
        "  - 1\n"
        "  - a\n"
        "  -\n"
    )
    assert formatters.serialize([{"one": 1, "two": 2}], ".yaml") == (
        "- one: 1\n"
        "  two: 2\n"
    )


def test_yaml_non_mapping_file_loads_as_empty_data_for_defaults(tmp_path):
    @snapclass("{self.name}.yml", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int = 7
        label: str = "default"

    path = tmp_path / "sample.yml"
    original = "- one\n- two\n"
    path.write_text(original, encoding="utf-8")

    loaded = Config.snapshots.get("sample")

    assert loaded.value == 7
    assert loaded.label == "default"
    assert path.read_text(encoding="utf-8") == original


def test_builtin_yaml_formatter_non_mapping_file_loads_as_empty_data(tmp_path):
    @snapclass("{self.name}.yml", stash=Stash(tmp_path), manual=True)
    class Config:
        name: str
        value: int = 7

    (tmp_path / "sample.yml").write_text("- one\n- two\n", encoding="utf-8")

    assert Config.snapshots.get("sample").value == 7


def test_json_and_json5_non_mapping_files_load_as_empty_data_for_defaults(tmp_path):
    @snapclass("{self.name}.json", stash=Stash(tmp_path), manual=True)
    class JSONConfig:
        name: str
        value: int = 7

    @snapclass("{self.name}.json5", stash=Stash(tmp_path), manual=True)
    class JSON5Config:
        name: str
        value: int = 9

    (tmp_path / "sample.json").write_text("[1, 2]\n", encoding="utf-8")
    (tmp_path / "sample.json5").write_text("[1, 2,]\n", encoding="utf-8")

    assert JSONConfig.snapshots.get("sample").value == 7
    assert JSON5Config.snapshots.get("sample").value == 9


def test_formatters_deserialize_non_mapping_structured_files_as_empty_data(tmp_path):
    yaml_path = tmp_path / "sample.yaml"
    json_path = tmp_path / "sample.json"
    json5_path = tmp_path / "sample.json5"
    terse_path = tmp_path / "sample.terse"

    yaml_path.write_text("- one\n- two\n", encoding="utf-8")
    json_path.write_text("[1, 2]\n", encoding="utf-8")
    json5_path.write_text("[1, 2,]\n", encoding="utf-8")
    terse_path.write_text("[1 2]\n", encoding="utf-8")

    assert formatters.deserialize(yaml_path, ".yaml") == {}
    assert formatters.deserialize(json_path, ".json") == {}
    assert formatters.deserialize(json5_path, ".json5") == {}
    assert formatters.deserialize(terse_path, ".terse") == {}


def test_formatters_deserialize_custom_formatter_non_mapping_as_empty_data(tmp_path):
    class ListFormatter(formatters.Formatter):
        @classmethod
        def extensions(cls) -> set[str]:
            return {".listish"}

        @classmethod
        def deserialize(cls, file_object):
            return [line.strip() for line in file_object]

        @classmethod
        def serialize(cls, data):
            return "\n".join(data)

    path = tmp_path / "sample.listish"
    path.write_text("one\ntwo\n", encoding="utf-8")

    assert formatters.deserialize(path, ".listish", formatter=ListFormatter) == {}


def test_repeated_yaml_serialization_keeps_comments_before_nested_mappings():
    data = YAMLFormatter.loads("meta:\n  info:\n    # title\n    name: first\n")
    data["meta"]["info"] = {"name": "next"}
    expected = "meta:\n  info:\n    # title\n    name: next\n"

    assert formatters.YAML.serialize(data) == expected
    assert formatters.YAML.serialize(data) == expected


@pytest.mark.parametrize("separator", ["  # jobs\n", "\n"])
def test_repeated_yaml_saves_preserve_lines_before_list_items(tmp_path, separator):
    @snapclass("queue.yml", stash=Stash(tmp_path), manual=True)
    class Queue:
        meta: dict
        history: list

    path = tmp_path / "queue.yml"
    path.write_bytes(f"meta: {{}}\nhistory:\n{separator}  - state: running\n".encode())
    queue = Queue.snapshots.get()
    # A quoted key forces subsequent saves to reuse the round-trip document.
    queue.meta = {"new: key": 1}
    queue.history = [*queue.history, {"state": "done"}]
    queue.snapshot.save()
    assert f"history:\n{separator}  - state: running\n  - state: done\n" in path.read_text(
        encoding="utf-8"
    )

    queue.history = queue.history[1:]
    queue.snapshot.save()
    assert f"history:\n{separator}  - state: done\n" in path.read_text(encoding="utf-8")
    queue.snapshot.load()
    assert queue.history == [{"state": "done"}]
    assert queue.meta == {"new: key": 1}


def test_yaml_save_preserves_nested_dataclass_comments(tmp_path):
    @dataclass
    class Nested:
        name: str = ""
        sschemas: float = 0.0

    @snapclass("{self.name}.yml", stash=Stash(tmp_path), manual=True)
    class Sample:
        name: str
        sschemas: float = 0.0
        nested: Nested = field(default_factory=Nested)

    path = tmp_path / "sample.yml"
    path.write_text(
        "# Header\n"
        "sschemas: 1        # Line\n"
        "\n"
        "nested:\n"
        "  # Nested header\n"
        "  name: n\n"
        "  sschemas: 2      # Nested line\n",
        encoding="utf-8",
    )

    sample = Sample.snapshots.get("sample")
    sample.sschemas = 3.0
    sample.nested.sschemas = 4.0
    sample.snapshot.save()

    text = path.read_text(encoding="utf-8")
    assert "# Header" in text
    assert "sschemas: 3.0      # Line" in text
    assert "  # Nested header" in text
    assert "  sschemas: 4.0    # Nested line" in text


def test_yaml_save_preserves_quote_style_for_existing_scalars(tmp_path):
    @snapclass("{self.name}.yml", stash=Stash(tmp_path), manual=True)
    class Sample:
        name: str
        s1: str = ""
        s2: str = ""
        s3: str = ""

    path = tmp_path / "sample.yml"
    path.write_text("s1: a\ns2: 'b'\ns3: \"c\"\n", encoding="utf-8")

    sample = Sample.snapshots.get("sample")
    sample.s1 = "d"
    sample.s2 = "e"
    sample.s3 = "f"
    sample.snapshot.save()

    assert path.read_text(encoding="utf-8") == "s1: d\ns2: 'e'\ns3: \"f\"\n"


def test_yaml_save_preserves_block_and_folded_scalar_styles(tmp_path):
    @snapclass("{self.name}.yml", stash=Stash(tmp_path), manual=True)
    class Prompt:
        name: str
        body: str = ""
        summary: str = ""

    path = tmp_path / "sample.yml"
    path.write_text(
        "body: |\n"
        "  line one\n"
        "  line two\n"
        "summary: >\n"
        "  folded one\n"
        "  folded two\n",
        encoding="utf-8",
    )

    prompt = Prompt.snapshots.get("sample")
    prompt.body = "line three\nline four\n"
    prompt.summary = "folded three folded four\n"
    prompt.snapshot.save()

    assert path.read_text(encoding="utf-8") == (
        "body: |\n"
        "  line three\n"
        "  line four\n"
        "summary: >\n"
        "  folded three folded four\n"
    )


def test_yaml_preservation_template_is_scoped_to_loaded_path(tmp_path):
    @snapclass("{self.name}.yml", stash=Stash(tmp_path), manual=True)
    class Sample:
        name: str
        value: str = ""

    source = tmp_path / "source.yml"
    source.write_text("# Source comment\nvalue: old\n", encoding="utf-8")

    sample = Sample.snapshots.get("source")
    sample.value = "new"
    sample.snapshot.save(tmp_path / "copy.yml")

    assert (tmp_path / "copy.yml").read_text(encoding="utf-8") == "value: new\n"
    assert source.read_text(encoding="utf-8") == "# Source comment\nvalue: old\n"


def test_typed_text_formatter_reads_plunkylib_style_legacy_file(tmp_path):
    @snapclass("{self.name}.txt", stash=Stash(tmp_path), manual=True, formatter=TypedTextFormatter)
    class PromptVars:
        name: str
        prompt: str
        count: int
        temperature: float
        enabled: bool

    divider = TypedTextFormatter.divider
    (tmp_path / "Legacy.txt").write_text(
        "prompt|str\n"
        "Line one\n"
        "Line two\n"
        f"{divider}\n"
        "count|int\n"
        "3\n"
        f"{divider}\n"
        "temperature|float\n"
        "0.7\n"
        f"{divider}\n"
        "enabled|bool\n"
        "False\n"
        f"{divider}\n",
        encoding="utf-8",
    )

    loaded = PromptVars.snapshots.get("Legacy")
    assert loaded.prompt == "Line one\nLine two"
    assert loaded.count == 3
    assert loaded.temperature == 0.7
    assert loaded.enabled is False


def test_typed_text_formatter_writes_plunkylib_style_sections(tmp_path):
    @snapclass("{self.name}.txt", stash=Stash(tmp_path), manual=True, formatter=TypedTextFormatter)
    class PromptVars:
        name: str
        prompt: str
        count: int
        enabled: bool

    PromptVars("Saved", "Hello", 2, True).snapshot.save()

    text = (tmp_path / "Saved.txt").read_text(encoding="utf-8")
    assert "prompt|str\nHello\n" in text
    assert "count|int\n2\n" in text
    assert "enabled|bool\nTrue\n" in text
    assert text.count(TypedTextFormatter.divider) == 3


def test_typed_text_formatter_handles_none_and_rejects_invalid_bool(tmp_path):
    encoded = TypedTextFormatter.dumps({"value": None})
    assert "value|NoneType\n" in encoded
    assert TypedTextFormatter.loads(encoded) == {"value": None}

    with pytest.raises(ValueError, match="Cannot parse bool"):
        TypedTextFormatter.loads(
            "enabled|bool\n"
            "maybe\n"
            f"{TypedTextFormatter.divider}\n"
        )


def test_default_txt_formatter_remains_raw_text(tmp_path):
    @snapclass("{self.name}.txt", stash=Stash(tmp_path), manual=True)
    class Text:
        name: str
        content: str

    Text("Raw", "hello\n").snapshot.save()

    assert (tmp_path / "Raw.txt").read_text(encoding="utf-8") == "hello\n"
