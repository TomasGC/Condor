"""Add to Gradle's verification metadata the checksums the build jobs recorded, and nothing else.

The candidate files are written by jobs that run code nobody has reviewed yet, so they are not trusted: an entry the
project already has must be there with the same trust, everything outside the list of components must be untouched,
and an added file may bring one plain sha256. The base file is rewritten in Gradle's own layout.

    python merge_checksums.py gradle/verification-metadata.xml linux.xml windows.xml
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from xml.dom import Node, minidom
from xml.parsers.expat import ExpatError

ROOT_TAG = "verification-metadata"
LIST_TAG = "components"
COMPONENT_KEY = ("group", "name", "version")
SHA256 = re.compile(r"[0-9a-f]{64}")
SHA256_ATTRIBUTES = {"value", "origin"}
# Notes Gradle keeps beside a checksum: they say where it came from, not what is trusted.
NOTES = {"origin", "reason"}
# What a printed name may hold: it comes from a candidate and lands in the log and the run summary.
UNPRINTABLE = re.compile(r"[^A-Za-z0-9_.+:-]")
INDENT = "   "


class Refused(Exception):
    """A candidate does more than add checksums, or a file is not verification metadata."""


def elements(node):
    return [child for child in node.childNodes if child.nodeType == Node.ELEMENT_NODE]


def attributes(element):
    return dict(element.attributes.items())


def canonical(element):
    """What an element says, whatever its layout."""
    text = "".join(c.data for c in element.childNodes if c.nodeType == Node.TEXT_NODE).strip()
    return element.tagName, tuple(sorted(attributes(element).items())), text, tuple(map(canonical, elements(element)))


def strip_layout(node):
    for child in list(node.childNodes):
        if child.nodeType == Node.TEXT_NODE and not child.data.strip():
            node.removeChild(child)
        else:
            strip_layout(child)


def parse(data):
    # A document type can declare entities. NUL bytes are refused with it: a UTF-16 file would hide one from this check.
    if b"\x00" in data or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise Refused("a file cannot be read: a document type or a UTF-16 file is not allowed")
    try:
        document = minidom.parseString(data)
    except (ExpatError, ValueError) as error:
        raise Refused(f"a file cannot be read: {error}") from error
    if document.documentElement.tagName != ROOT_TAG:
        raise Refused(f"a file cannot be read: it is not a {ROOT_TAG} file")
    strip_layout(document)
    return document


def component_list(document):
    found = [child for child in elements(document.documentElement) if child.tagName == LIST_TAG]
    if len(found) != 1:
        raise Refused(f"only checksums may be added: a file needs one <{LIST_TAG}>")
    return found[0]


def surroundings(document):
    """Everything but the components themselves: the schema, the configuration and any other section."""
    root = document.documentElement
    sections = tuple(
        (child.tagName, tuple(sorted(attributes(child).items()))) if child.tagName == LIST_TAG else canonical(child)
        for child in elements(root)
    )
    return tuple(sorted(attributes(root).items())), sections


def expect(element, tag, names):
    if element.tagName != tag or set(attributes(element)) != set(names):
        raise Refused(f"unexpected <{element.tagName}> with {sorted(attributes(element))} where a <{tag}> is expected")


def entries(document):
    """{(group, name, version): (component, {artifact name: artifact})}."""
    found = {}
    for component in elements(component_list(document)):
        expect(component, "component", COMPONENT_KEY)
        key = tuple(component.getAttribute(name) for name in COMPONENT_KEY)
        if key in found:
            raise Refused(f"listed twice: {':'.join(key)}")
        artifacts = {}
        for artifact in elements(component):
            expect(artifact, "artifact", ["name"])
            name = artifact.getAttribute("name")
            if name in artifacts:
                raise Refused(f"listed twice: {':'.join(key)} {name}")
            artifacts[name] = artifact
        found[key] = (component, artifacts)
    return found


def trust(artifact):
    """What the file would accept for an artifact."""
    return sorted(
        (c.tagName, tuple(sorted((k, v) for k, v in attributes(c).items() if k not in NOTES)), canonical(c)[3])
        for c in elements(artifact)
    )


def plain_sha256(artifact, label):
    checks = elements(artifact)
    if len(checks) == 1:
        check = checks[0]
        if (
            check.tagName == "sha256"
            and set(attributes(check)) <= SHA256_ATTRIBUTES
            and not elements(check)
            and SHA256.fullmatch(check.getAttribute("value"))
        ):
            return check.getAttribute("value"), check.getAttribute("origin")
    raise Refused(f"a new entry must be one plain sha256: {label}")


def additions(base, candidates):
    """{(component key, artifact name): (sha256, origin)} that the candidates bring."""
    known = entries(base)
    new = {}
    for candidate in candidates:
        if surroundings(candidate) != surroundings(base):
            raise Refused("only checksums may be added: something else in the file differs")
        seen = entries(candidate)
        for key, (_, artifacts) in known.items():
            for name, artifact in artifacts.items():
                label = f"{':'.join(key)} {name}"
                other = seen.get(key, (None, {}))[1].get(name)
                if other is None:
                    raise Refused(f"removed: {label}")
                if trust(other) != trust(artifact):
                    raise Refused(f"changed: {label}")
        for key, (_, artifacts) in seen.items():
            for name, artifact in artifacts.items():
                if name in known.get(key, (None, {}))[1]:
                    continue
                label = f"{':'.join(key)} {name}"
                value = plain_sha256(artifact, label)
                if new.setdefault((key, name), value)[0] != value[0]:
                    raise Refused(f"different checksums for the same new file: {label}")
    return new


def element(document, tag, **values):
    created = document.createElement(tag)
    for name, value in values.items():
        created.setAttribute(name, value)
    return created


def insert_in_order(parent, child, key):
    """Before the first sibling that sorts after it; the entries already there keep their order."""
    later = next((sibling for sibling in elements(parent) if key(sibling) > key(child)), None)
    parent.insertBefore(child, later)


def merge(base_data, candidate_data):
    """The base file with the candidates' new checksums, and how many there are."""
    base = parse(base_data)
    new = additions(base, [parse(data) for data in candidate_data])
    if not new:
        return base_data, 0
    known = entries(base)
    parent = component_list(base)
    components = {key: component for key, (component, _) in known.items()}
    for (key, name), (value, origin) in sorted(new.items()):
        if key not in components:
            components[key] = element(base, "component", **dict(zip(COMPONENT_KEY, key)))
            insert_in_order(parent, components[key], lambda c: tuple(c.getAttribute(n) for n in COMPONENT_KEY))
        artifact = element(base, "artifact", name=name)
        artifact.appendChild(element(base, "sha256", value=value, origin=origin))
        insert_in_order(components[key], artifact, lambda a: a.getAttribute("name"))
    merged = base.toprettyxml(indent=INDENT, encoding="UTF-8")
    if b"\r\n" in base_data:
        merged = merged.replace(b"\n", b"\r\n")
    return merged, len(new)


def report(base_data, merged_data):
    """One line per library that got checksums; those on an already pinned version first, to be looked at."""
    known = entries(parse(base_data))
    lines = []
    for key, (_, artifacts) in entries(parse(merged_data)).items():
        added = [name for name in artifacts if name not in known.get(key, (None, {}))[1]]
        if added:
            pinned = key in known
            label = ":".join(UNPRINTABLE.sub("?", part) for part in key)
            names = ", ".join(UNPRINTABLE.sub("?", name) for name in added)
            state = "ALREADY PINNED, new file" if pinned else "new"
            lines.append((not pinned, label, f"{label} ({state}): {names}"))
    return [line for _, _, line in sorted(lines)]


def publish(name, text):
    """Append to the file a runner names in an environment variable; nothing outside a runner."""
    if os.environ.get(name):
        with open(os.environ[name], "a", encoding="utf-8") as target:
            target.write(text)


def main(argv):
    try:
        if len(argv) < 2:
            raise Refused("usage: merge_checksums.py BASE CANDIDATE [CANDIDATE ...]")
        base, *candidates = [Path(name) for name in argv]
        original = base.read_bytes()
        merged, added = merge(original, [path.read_bytes() for path in candidates])
        lines = report(original, merged)
    except (Refused, OSError) as error:
        # The message can quote a candidate: no control character may start a second workflow command.
        print("::error::" + re.sub(r"[\x00-\x1f]", " ", str(error)))
        return 1
    if added:
        base.write_bytes(merged)
    print(f"{added} checksum(s) added")
    for line in lines:
        print(f"  + {line}")
    listing = "".join(f"- `{line}`\n" for line in lines)
    publish("GITHUB_STEP_SUMMARY", f"### {added} checksum(s) added\n\n{listing}")
    publish("GITHUB_OUTPUT", f"added={added}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
