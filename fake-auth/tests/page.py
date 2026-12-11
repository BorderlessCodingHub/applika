"""A small HTML tree for the dev page's tests: the standard library's
parser, elements with their attributes, children and text."""

from collections.abc import Callable, Iterator
from html.parser import HTMLParser

VOID = {
    'area',
    'base',
    'br',
    'col',
    'embed',
    'hr',
    'img',
    'input',
    'link',
    'meta',
    'source',
    'track',
    'wbr',
}


class Node:
    def __init__(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
        parent: 'Node | None',
    ) -> None:
        self.tag = tag
        # A bare attribute (`hidden`, `data-count`) reads as ''.
        self.attrs = {name: value or '' for name, value in attrs}
        self.parent = parent
        self.children: list[Node | str] = []

    def __repr__(self) -> str:
        return f'<{self.tag} {self.attrs}>'

    @property
    def classes(self) -> set[str]:
        return set(self.attrs.get('class', '').split())

    @property
    def hidden(self) -> bool:
        return 'hidden' in self.attrs

    def walk(self) -> Iterator['Node']:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def all(self, tag: str | None = None, **attrs: str) -> list['Node']:
        """Every element below with ``tag`` and each attribute given
        (``class_`` matches one class, ``for_`` is ``for``, ``data_x`` is
        ``data-x``)."""

        def matches(node: Node) -> bool:
            if tag is not None and node.tag != tag:
                return False
            for name, value in attrs.items():
                if name == 'class_':
                    if value not in node.classes:
                        return False
                elif (
                    node.attrs.get(name.rstrip('_').replace('_', '-')) != value
                ):
                    return False
            return True

        return [node for node in self.walk() if matches(node)]

    def one(self, tag: str | None = None, **attrs: str) -> 'Node':
        found = self.all(tag, **attrs)
        assert len(found) == 1, (tag, attrs, found)
        return found[0]

    def has(self, predicate: Callable[['Node'], bool]) -> bool:
        return any(predicate(node) for node in self.walk())

    @property
    def text(self) -> str:
        parts: list[str] = []
        for child in self.children:
            parts.append(child if isinstance(child, str) else child.text)
        return ''.join(parts)

    def shown_text(self) -> str:
        """The text of the children that are not ``hidden``."""
        parts: list[str] = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif not child.hidden:
                parts.append(child.shown_text())
        return ''.join(parts)


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node('#document', [], None)
        self.current = self.root

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self.current.children.append(Node(tag, attrs, self.current))

    def handle_endtag(self, tag: str) -> None:
        node: Node | None = self.current
        while node is not None and node is not self.root and node.tag != tag:
            node = node.parent
        if node is not None and node is not self.root:
            self.current = node.parent or self.root

    def handle_data(self, data: str) -> None:
        self.current.children.append(data)


def parse(html: str) -> Node:
    builder = _Builder()
    builder.feed(html)
    builder.close()
    return builder.root
