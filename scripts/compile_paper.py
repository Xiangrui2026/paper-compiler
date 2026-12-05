"""Inspect a Vault paper draft or prepare a self-contained LaTeX project."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import string
import subprocess
import sys
import tempfile
from urllib.parse import unquote


STYLE = Path(__file__).resolve().parents[1] / "assets/arxiv"
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
NESTED_AI = re.compile(r"[\s>]*(?:[-+*]\s+|\d+[.)]\s+)?(?:`{3,}|~{3,})\s*ai(?:\s|$)", re.I)
IMAGE = re.compile(r"\s*!\[[^\[\]\n]*\]\((?:<([^>\n]+)>|([^\s()]+))\)\s*")
EMBED = re.compile(r"\s*!\[\[([^\]#|\n]+)\]\]\s*")
CAPTION = re.compile(r"\s*(?:图注(?:中文)?|Caption)\s*[:：]\s*(\S.*?)\s*$", re.I)
ENGLISH_CAPTION = re.compile(r"\s*(?:图注英文|English caption)\s*[:：]\s*(\S.*?)\s*$", re.I)
ABSTRACT_LABEL = re.compile(r"(中文|英文|关键词|Keywords)[:：](.*)", re.I)
SPECIAL_NOTE = re.compile(r" {0,3}(?:[-*+]\s+)?特殊引文\s*([1-9][0-9]*)\s*[:：]\s*(.*)")
CITEKEY = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_:+./-]*\Z")
ENTRY = re.compile(r"(?im)^\s*@(?!(?:string|comment|preamble)\b)\w+\s*[{(]\s*([^,\s]+)\s*,")
PRIVATE = re.compile(
    r"(?P<code>(?<!`)(?P<ticks>`+)(?!`)[\s\S]*?(?<!`)(?P=ticks)(?!`))"
    r"|(?P<math>(?<!\\)\$\$[\s\S]+?(?<!\\)\$\$"
    r"|(?<![\\$])\$(?![\s$])(?:\\.|[^$\n])+?(?<!\s)\$(?![\d$]))"
    r"|(?P<escape>\\[" + re.escape(string.punctuation) + r"])"
    r"|(?P<citation>\^\{(?:\\[{}\\]|[^{}\\\r\n]|\\(?![{}\\]))*\}|\^\{)"
    r"|(?P<embed>!\[\[)"
    r"|(?P<comment>\\)"
)
COMMENT_END = re.compile(r"(?<!\\)\\(?!\\)")
FIGURE_ENDINGS = {".pdf", ".png", ".jpg", ".jpeg"}


def closing_fence(lines, index, marker):
    close = re.compile(r" {0,3}" + re.escape(marker[0]) + r"{" + str(len(marker)) + r",}\s*")
    for end in range(index + 1, len(lines)):
        if close.fullmatch(lines[end]):
            return end
    raise ValueError(f"Unclosed code fence near manuscript line {index + 1}.")


def parse_preamble(lines):
    sections = {"metadata": [], "specification": []}
    section = "metadata"
    index = 1
    while index < len(lines):
        line = lines[index]
        if line.strip() == "---":
            return {key: "\n".join(value).strip() for key, value in sections.items()}, index
        if opening := FENCE.fullmatch(line):
            end = closing_fence(lines, index, opening[1])
            sections[section].extend(lines[index:end + 1])
            index = end + 1
            continue
        if re.fullmatch(r" {0,3}##\s+Specification(?:\s+#+)?\s*", line, re.I):
            if section == "specification":
                raise ValueError("Use one ## Specification section before the body separator.")
            section = "specification"
        else:
            sections[section].append(line)
        index += 1
    raise ValueError("Expected a --- separator after Metadata and any Specification.")


def parse_draft(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip()), 0)
    if lines and lines[start].strip() == "---":
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() == "---"), None)
        if end is None:
            raise ValueError("YAML frontmatter is unclosed.")
        lines = lines[end + 1:]
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines or not re.fullmatch(r"##\s+Metadata\s*", lines[0], re.I):
        raise ValueError("Expected a top-level ## Metadata after optional YAML.")
    preamble, divider = parse_preamble(lines)

    blocks, prose, reference_notes = [], [], ""
    index = divider + 1
    while index < len(lines):
        line = lines[index]
        if re.fullmatch(r" {0,3}##\s+引用文献说明(?:\s+#+)?\s*", line):
            while prose and not prose[-1].strip():
                prose.pop()
            if prose and prose[-1].strip() == "---":
                prose.pop()
            reference_notes = "\n".join(lines[index + 1:]).strip()
            break
        opening = FENCE.fullmatch(line)
        if not opening:
            if NESTED_AI.match(line):
                raise ValueError("Move private ai fences to the top level or use inline comments.")
            prose.append(line)
            index += 1
            continue
        blocks.append(("prose", "\n".join(prose)))
        prose = []
        marker, info = opening.groups()
        end = closing_fence(lines, index, marker)
        is_private = re.match(r"\s*ai(?:\s|$)", info, re.I) is not None
        text = lines[index + 1:end] if is_private else lines[index:end + 1]
        blocks.append(("ai" if is_private else "code", "\n".join(text)))
        index = end + 1
    blocks.append(("prose", "\n".join(prose)))
    return preamble, reference_notes, blocks


def plain_markdown(value):
    return "".join("\\" + char if char in string.punctuation else char for char in value)


def special_notes(reference_instructions, count):
    """Read publishable footnote text explicitly declared in the private notes."""
    lines = reference_instructions.splitlines()
    notes = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        if opening := FENCE.fullmatch(line):
            # An unfinished example or private comment is wholly private.
            try:
                index = closing_fence(lines, index, opening[1]) + 1
            except ValueError:
                break
            continue
        index += 1
        if not (match := SPECIAL_NOTE.fullmatch(line)):
            continue
        number = int(match[1])
        if number in notes:
            raise ValueError(f"Repeated 特殊引文 {number} in 引用文献说明.")
        text = match[2].strip()
        if not text:
            raise ValueError(f"特殊引文 {number} needs footnote text.")
        notes[number] = text
    if notes:
        expected = set(range(1, count + 1))
        missing = sorted(expected - notes.keys())
        extra = sorted(notes.keys() - expected)
        if missing or extra:
            raise ValueError(f"特殊引文 numbers must match body ^{{=}} markers. Missing: {missing}; extra: {extra}.")
        return [notes[number] for number in range(1, count + 1)]
    return None


def resolve_image(target, draft, vault, wiki):
    ref = Path(unquote(target))
    if ref.is_absolute() or ref.drive or ".." in ref.parts:
        raise ValueError(f"Image requires a relative path within the draft or Vault: {target}")
    roots = [draft.parent]
    if vault:
        roots += [vault, vault / "Attachments"]
    matches = set()
    for root in roots:
        candidate = (root / ref).resolve()
        if candidate.is_relative_to(root.resolve()) and candidate.is_file():
            matches.add(candidate)
    if not matches and wiki and vault and len(ref.parts) == 1:
        attachment_root = (vault / "Attachments").resolve()
        matches = {
            item.resolve() for item in attachment_root.rglob(ref.name)
            if item.is_file() and item.resolve().is_relative_to(attachment_root)
        }
    if len(matches) != 1:
        raise ValueError(f"Image path must resolve to exactly one file: {target}")
    source = matches.pop()
    if source.suffix.lower() not in FIGURE_ENDINGS:
        raise ValueError(f"Convert figure to PDF, PNG or JPEG before compiling: {target}")
    return source


class Manuscript:
    def __init__(self, draft, blocks, spec=None, stage=None, vault=None):
        self.draft = draft
        self.blocks = blocks
        self.spec = spec
        self.stage = stage
        self.vault = vault
        self.titles = Counter()
        self.item_keys = {}
        self.keys = Counter()
        self.specials = 0
        self.figures = 0

    def citation(self, token):
        body = token[2:-1].strip()
        if not token.endswith("}") or not body:
            raise ValueError("Malformed ^{...} in public prose.")
        if body == "=":
            self.specials += 1
            if self.spec is None:
                return ""
            notes = self.spec.get("specials", [])
            if self.specials > len(notes):
                raise ValueError(f"Missing text for ^{{=}} marker {self.specials}. "
                                 f"Add 特殊引文 {self.specials}：… under ## 引用文献说明.")
            return "^[" + plain_markdown(notes[self.specials - 1]) + "]"
        label = re.sub(r"\\([{}\\])", r"\1", body)
        if identity := re.fullmatch(r".+\|zotero:([A-Z0-9]{8})", label):
            self.item_keys[label] = identity[1]
        self.titles[label] += 1
        if self.spec is None:
            return ""
        key = self.spec.get("citations", {}).get(label)
        if not key or not CITEKEY.fullmatch(key):
            raise ValueError(f"No usable citation key for Zotero title: {label}")
        self.keys[key] += 1
        return f" [@{key}]"

    def public_prose(self, prose):
        pieces, cursor = [], 0
        while match := PRIVATE.search(prose, cursor):
            pieces.append(prose[cursor:match.start()])
            cursor = match.end()
            if match.lastgroup == "comment":
                line_end = prose.find("\n", cursor)
                end = COMMENT_END.search(prose, cursor, len(prose) if line_end == -1 else line_end)
                if end is None:
                    raise ValueError("Unclosed inline AI comment. Protect literal backslashes with Markdown escaping.")
                cursor = end.end()
            elif match.lastgroup == "citation":
                pieces.append(self.citation(match[0]))
            elif match.lastgroup == "embed":
                raise ValueError("Place an Obsidian figure on its own line before its ai caption block.")
            else:
                pieces.append(match[0])
        pieces.append(prose[cursor:])
        return "".join(pieces)

    def figure(self, target, wiki, note):
        lines = note.splitlines()
        captions = [m[1] for line in lines if (m := CAPTION.fullmatch(line))]
        english = [m[1] for line in lines if (m := ENGLISH_CAPTION.fullmatch(line))]
        if len(captions) != 1:
            raise ValueError(f"Expected exactly one 图注： line in the ai fence following {target}")
        if len(english) > 1:
            raise ValueError(f"Expected at most one 图注英文： line for {target}")
        self.figures += 1
        if self.spec is None:
            return ""
        source = resolve_image(target, self.draft, self.vault, wiki)
        relative = f"assets/figure-{self.figures:02d}{source.suffix.lower()}"
        destination = self.stage / relative
        destination.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, destination)
        caption = "  \n".join(plain_markdown(line) for line in captions + english)
        return f"![{caption}]({relative})"

    def normalize(self):
        result = []
        for index, (kind, content) in enumerate(self.blocks):
            if kind == "ai":
                continue
            if kind == "code":
                result.append(content)
                continue
            lines = content.rstrip().splitlines()
            if lines and (match := IMAGE.fullmatch(lines[-1]) or EMBED.fullmatch(lines[-1])):
                target = next(part for part in match.groups() if part is not None)
                following = self.blocks[index + 1:index + 2]
                note = following[0][1] if following and following[0][0] == "ai" else ""
                result.append(self.public_prose("\n".join(lines[:-1])))
                result.append(self.figure(target, match.re is EMBED, note))
            else:
                result.append(self.public_prose(content))
        return "\n\n".join(chunk.strip("\n") for chunk in result if chunk.strip()) + "\n"


def load_spec(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("The paper configuration must be a JSON object.")
    for key in ("title", "author", "affiliation", "keywords", "language"):
        value = data.get(key, "")
        if not isinstance(value, str) or "\n" in value or "\r" in value:
            raise ValueError(f"Expected a single line of text for {key}.")
    if not data.get("title", "").strip():
        raise ValueError("The paper title is required.")
    refs, notes = data.get("citations", {}), data.get("specials", [])
    if not isinstance(refs, dict) or any(not isinstance(key, str) for key in refs.values()):
        raise ValueError("citations must map Zotero titles to BibTeX keys.")
    if not isinstance(notes, list) or any(
        not isinstance(note, str) or not note.strip() or len(note.splitlines()) != 1 for note in notes
    ):
        raise ValueError("specials must be a list of nonempty single-line notes.")
    return data


def bibliography(path, keys, stage):
    if not keys:
        return
    if not path:
        raise ValueError("Citations require a verified bibliography file (--bib).")
    original = path.read_bytes()
    entries = ENTRY.findall(original.decode("utf-8-sig"))
    if duplicates := [key for key, count in Counter(k.casefold() for k in entries).items() if count > 1]:
        raise ValueError("Repeated bibliography keys: " + ", ".join(duplicates))
    if missing := sorted(set(keys).difference(entries)):
        raise ValueError("Bibliography keys missing: " + ", ".join(missing))
    (stage / "references.bib").write_bytes(original)


def walk(value):
    if isinstance(value, dict):
        if "t" in value:
            yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def pandoc(argv, text, cwd):
    completed = subprocess.run(argv, input=text, cwd=cwd, encoding="utf-8", capture_output=True, timeout=90)
    if completed.returncode:
        raise ValueError(completed.stderr.strip() or "Pandoc failed.")
    if completed.stderr.strip():
        print(completed.stderr.strip(), file=sys.stderr)
    return completed.stdout


def abstract_label(inlines):
    if not inlines or inlines[0]["t"] != "Str":
        return None, inlines
    match = ABSTRACT_LABEL.fullmatch(inlines[0]["c"])
    if not match:
        return None, inlines
    label, attached = match.groups()
    remainder = inlines[1:]
    if attached:
        remainder = [{"t": "Str", "c": attached}, *remainder]
    elif remainder and remainder[0]["t"] == "Space":
        remainder = remainder[1:]
    return label.casefold(), remainder


def abstract_fields(blocks):
    if not blocks or blocks[0]["t"] not in ("Para", "Plain") or (
        abstract_label(blocks[0]["c"])[0] not in ("中文", "英文")
    ):
        return {"abstract": {"t": "MetaBlocks", "c": blocks}}

    names = {"中文": "abstract", "英文": "abstract-en"}
    keyword_names = {"关键词": ("中文", "keywords"), "keywords": ("英文", "keywords-en")}
    fields = {}
    language = None
    for block in blocks:
        if block["t"] not in ("Para", "Plain"):
            fields[names[language]]["c"].append(block)
            continue
        paragraph = []
        lines = [[]]
        for inline in block["c"]:
            if inline["t"] in ("SoftBreak", "LineBreak"):
                lines.append([])
            else:
                lines[-1].append(inline)
        for line in lines:
            label, content = abstract_label(line)
            if label and paragraph:
                fields[names[language]]["c"].append({"t": block["t"], "c": paragraph})
                paragraph = []
            if label in names:
                language = label
                if names[language] in fields:
                    raise ValueError(f"Repeated abstract label: {label}")
                fields[names[language]] = {"t": "MetaBlocks", "c": []}
            elif label in keyword_names:
                expected, key = keyword_names[label]
                if expected != language or key in fields or not content:
                    raise ValueError(f"Expected a single nonempty {label} line in its own abstract.")
                fields[key] = {"t": "MetaInlines", "c": content}
                continue
            if content:
                if paragraph:
                    paragraph.append({"t": "SoftBreak"})
                paragraph.extend(content)
        if paragraph:
            fields[names[language]]["c"].append({"t": block["t"], "c": paragraph})
    if not all(fields.get(name, {}).get("c") for name in names.values()):
        raise ValueError("A bilingual abstract needs text after both 中文: and 英文: labels.")
    return fields


def paper_ast(document, manuscript):
    citations = Counter()
    headers = []
    for node in walk(document["blocks"]):
        kind, value = node["t"], node.get("c")
        if kind == "Cite":
            citations.update(item["citationId"] for item in value[0])
        elif kind == "Image":
            path = value[2][0]
            if not re.fullmatch(r"assets/figure-\d+\.(?:pdf|png|jpe?g)", path) or not (manuscript.stage / path).is_file():
                raise ValueError("Images must be standalone with a following ai caption block.")
        elif kind == "Header":
            if value[0] < 2:
                raise ValueError("Use ## as the first level of manuscript headings.")
            headers.append(value)
        elif kind == "CodeBlock" and any(label.casefold() == "ai" for label in value[0][1]):
            raise ValueError("Move private ai fences to the top level or use inline comments.")
    if citations != manuscript.keys:
        raise ValueError("The parsed citation keys do not match ^{Zotero title} markers.")

    spec = manuscript.spec
    meta = {
        key: {"t": "MetaString", "c": spec[key]}
        for key in ("title", "author", "affiliation", "keywords") if spec.get(key)
    }
    meta["chinese"] = {"t": "MetaBool", "c": spec.get("language", "").startswith("zh")}
    meta["has-bibliography"] = {"t": "MetaBool", "c": bool(citations)}
    blocks = document["blocks"]
    for index, block in enumerate(blocks):
        if block["t"] != "Header" or block["c"][0] != 2:
            continue
        heading = "".join(x.get("c", "") for x in block["c"][2] if x["t"] == "Str")
        if heading.casefold() not in ("摘要", "abstract"):
            continue
        end = next(
            (i for i in range(index + 1, len(blocks)) if blocks[i]["t"] == "Header" and blocks[i]["c"][0] == 2),
            len(blocks),
        )
        meta.update(abstract_fields(blocks[index + 1:end]))
        if "abstract-en" in meta:
            meta["chinese"] = {"t": "MetaBool", "c": True}
        del blocks[index:end]
        break
    for header in headers:
        header[0] -= 1
    document["meta"] = meta
    return document


def inspect(args):
    preamble, notes, blocks = parse_draft(args.draft)
    manuscript = Manuscript(args.draft, blocks)
    manuscript.normalize()
    result = {
        **preamble, "reference_instructions": notes, "citations": list(manuscript.titles),
        "special_markers": manuscript.specials, "figures": manuscript.figures,
    }
    if manuscript.item_keys:
        result["zotero_item_keys"] = manuscript.item_keys
    notes = special_notes(notes, manuscript.specials)
    if notes is not None:
        result["special_footnotes"] = notes
    print(json.dumps(result, ensure_ascii=False, indent=2))


def render(args):
    draft, output = args.draft.resolve(), args.output.resolve()
    if output.exists() or not output.parent.is_dir():
        raise ValueError("Choose a new output directory with an existing parent.")
    binary = shutil.which(str(args.pandoc)) if not args.normalized_only else None
    if not args.normalized_only and not binary:
        raise ValueError("Pandoc is unavailable. Pass the path to pandoc.exe with --pandoc.")
    _, instructions, blocks = parse_draft(draft)
    spec = load_spec(args.spec)
    manuscript = Manuscript(draft, blocks)
    manuscript.normalize()
    notes = special_notes(instructions, manuscript.specials)
    if notes is not None:
        spec["specials"] = notes
    vault = args.vault_root.resolve() if args.vault_root else None
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "project"
        stage.mkdir()
        manuscript = Manuscript(draft, blocks, spec, stage, vault)
        markdown = manuscript.normalize()
        if manuscript.specials != len(spec.get("specials", [])):
            raise ValueError("The count of configured special notes does not match ^{=} markers.")
        if args.normalized_only:
            (stage / "body.md").write_text(markdown, encoding="utf-8")
        else:
            bibliography(args.bib, manuscript.keys, stage)
            reader = "markdown-raw_tex-raw_html-yaml_metadata_block-raw_attribute"
            document = json.loads(pandoc([binary, "-f", reader, "-t", "json"], markdown, stage))
            ast = paper_ast(document, manuscript)
            tex = pandoc(
                [binary, "-f", "json", "-t", "latex", "--standalone", "--natbib",
                 "--template", str(STYLE / "paper.latex")],
                json.dumps(ast, ensure_ascii=False), stage,
            )
            (stage / "main.tex").write_text(tex, encoding="utf-8")
            for name in ("arxiv.sty", "LICENSE-arxiv-style.txt"):
                shutil.copyfile(STYLE / name, stage / name)
        if output.exists():
            raise ValueError("The output directory was created by another process.")
        stage.rename(output)
    print(output)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    inspect_parser = commands.add_parser("inspect")
    inspect_parser.add_argument("draft", type=Path)
    inspect_parser.set_defaults(run=inspect)
    render_parser = commands.add_parser("render")
    render_parser.add_argument("draft", type=Path)
    render_parser.add_argument("--spec", type=Path, required=True)
    render_parser.add_argument("--output", type=Path, required=True)
    render_parser.add_argument("--bib", type=Path)
    render_parser.add_argument("--vault-root", type=Path)
    render_parser.add_argument("--pandoc", default="pandoc")
    render_parser.add_argument("--normalized-only", action="store_true")
    render_parser.set_defaults(run=render)
    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"paper-compiler: {exc}\n")


if __name__ == "__main__":
    main()
