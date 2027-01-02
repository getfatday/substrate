"""The kind model: every type the parser, binder and validator pass between them.

A kind definition is itself an instance of the built-in `kind` kind (KIND below), and the
manifest is an instance of the built-in `manifest` kind (MANIFEST). Both are checked by the
same validator as any host document.
"""
from __future__ import annotations

import enum
import functools
import re
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

# The schema a host's files are written in, as its manifest records it, and as a kind may record
# it too. One more than the number of migrations (migrations/): each moves a host's files from one
# version to the next.
SCHEMA_VERSION = 5


# The kinds the workflow library ships, which every host that takes the library registers and binds
# to each kind's default folders (D151), and its playbooks check by name with `check --as` wherever a
# file sits. Each is library/kinds/<name>.md,
# written by define from library/kinds/<name>/answers.json.
# Claude Code's built-in commands, their aliases and its bundled skills, as the commands reference
# lists them on 2026-12-23 (https://code.claude.com/docs/en/commands). A project skill of one of
# these names replaces it in that repository, so no skill Substrate writes into a host takes one
# (D125), and define refuses a kind whose skill would (D122). A later build can add a name this lacks.
BUILTIN_COMMANDS = frozenset({
    "access", "add-dir", "advisor", "agents", "allowed-tools", "android", "app",
    "artifact-capabilities", "artifact-diagramming", "artifacts", "auto-mode-setup", "autocompact",
    "autofix-pr", "background", "batch", "bg", "big-bets", "branch", "btw", "buddy", "bug", "cd",
    "changelog", "checkpoint", "checkup", "chrome", "claude-api", "claude-approvals",
    "claude-in-chrome", "clear", "code-review", "color", "compact", "config", "context", "continue",
    "copy", "cost", "dataviz", "debug", "deep-research", "design", "design-sync", "desktop", "diff",
    "doctor", "effort", "eval-builder", "exit", "export", "fast", "feedback",
    "fewer-permission-prompts", "focus", "fork", "goal", "heapdump", "help", "hooks", "ide",
    "import", "init", "insights", "install-github-app", "install-slack-app", "ios", "keybindings",
    "list-agents", "login", "logout", "loop", "mcp", "memory", "mobile", "model", "motion", "new",
    "notifications", "output-style", "passes", "permissions", "plan", "plugin", "plugin-authoring",
    "powerup", "pr-comments", "privacy-settings", "proactive", "project", "quit", "radio",
    "rate-limit-options", "rc", "recap", "release-notes", "reload-plugins", "reload-skills",
    "remote-control", "remote-env", "rename", "reset", "restart", "resume", "review", "rewind",
    "routines", "run", "run-skill-generator", "sandbox", "schedule", "scroll-speed",
    "security-review", "settings", "setup-bedrock", "setup-vertex", "share", "ship", "simplify",
    "skill-doctor", "skills", "slides", "stats", "status", "statusline", "steward", "stickers",
    "stop", "subtask", "tags", "tasks", "team-onboarding", "teleport", "terminal-setup", "theme",
    "tui", "ultraplan", "ultrareview", "undo", "update", "update-config", "upgrade", "usage",
    "usage-credits", "verify", "vim", "voice", "web-setup", "whiteboard", "workflow-authoring",
    "workflows",
})
# Every kind Substrate ships, library/kinds/<name>.md: the names a host's own kind may take only by
# extending (D122). tests/unit/test_library_kinds.py holds the list to the folder.
LIBRARY_KINDS = frozenset({"adapter", "agent", "agent-record", "attempt-log", "command", "decision-log", "eval-result", "feature-map", "goal", "hypothesis", "kind", "overlay", "plan", "playbook", "pr-description", "principle", "procedure", "prompt", "resume-note", "skill", "work-model"})
WORKFLOW_KINDS = ("goal", "hypothesis", "plan", "resume-note", "decision-log", "attempt-log", "agent-record", "eval-result", "pr-description", "feature-map")
# The texts that agents follow. Their definitions are written by hand, and a host with the library gets
# their operations and skills too, whose create step is the playbook that writes such a text. A
# principle comes before the skill it extends, since the first collection that matches binds a file.
TEXT_KINDS = ("principle", "skill", "playbook", "agent", "prompt")


class FieldType(enum.Enum):
    STRING = "string"
    ENUM = "enum"
    DATE = "date"
    NUMBER = "number"
    BOOL = "bool"
    LINK = "link"
    LINKS = "links"
    LIST = "list"
    MAPPING = "mapping"  # a frontmatter mapping; its keys and values are not checked
    RECORD = "record"  # the rows of a body table, each a record of column -> cell text


class Source(enum.Enum):
    FRONTMATTER = "frontmatter"  # the frontmatter key named like the field
    BODY = "body"  # a regex over the prose body; group 1, or the whole match, is the value
    TABLE = "table"  # the first table under an H2 heading
    PATH = "path"  # the file's own path: pattern says which path it gives, such as `docs/{lang}/{page} -> docs/en/{page}`
    COLUMN = "column"  # a column of a tsv kind's file, named like the field; pattern, when given, is a regex each cell must match


class Format(enum.Enum):
    """What a kind's files are written in."""

    MARKDOWN = "markdown"  # frontmatter, H2 sections and body tables
    TSV = "tsv"  # a header row naming the kind's fields in order, then one record per row

    @property
    def suffix(self) -> str:
        """The file extension a file of this format has, which is the only kind of file it binds."""
        return {Format.MARKDOWN: ".md", Format.TSV: ".tsv"}[self]

    @classmethod
    def of(cls, path: str) -> Format | None:
        """The format a file's extension says it is written in, or None for one no kind reads."""
        return next((f for f in cls if path.endswith(f.suffix)), None)


class Role(enum.Enum):
    ENTRY = "entry"
    PROCEDURE = "procedure"
    OVERLAY = "overlay"  # missing fields are read from the instance its `extends` link names


class Mode(enum.Enum):
    """How a new instance is written."""

    TEMPLATE = "template"  # from the kind's create template
    CONVERSATIONAL = "conversational"  # by asking the kind's phases in order, then writing the template
    REVERSE = "reverse"  # accepted in a kind and read as TEMPLATE: nothing writes from a source yet

    @classmethod
    def read(cls, value: str) -> Mode:
        """The mode a kind's `mode` value gives. Raises ValueError for an unknown one."""
        mode = cls(value)
        return cls.TEMPLATE if mode is cls.REVERSE else mode


class Cardinality(enum.Enum):
    ONE = "one"  # a link field
    MANY = "many"  # a links field


class HookKind(enum.Enum):
    """What a hook on a lifecycle move does."""

    GUARD = "guard"  # judged before the move; a failure refuses it and changes nothing
    ACTION = "action"  # a skill run after the move; a failure is reported, and the move stands
    NOTIFY = "notify"  # tells someone after the move; it never blocks, and a failure is only noted


class OpPosition(enum.Enum):
    """Where a logic file's hook goes in the operation it names."""

    BEFORE = "before"
    AFTER = "after"


ANY = "*"  # a hook's `from` that matches every state
READS = ("store", "list", "get", "validate")  # the routes every kind's skill has beside its operations (kindskill.py)
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")  # a `{field}` in a placement path
DEPENDS_ON = "depends-on"  # the link that a file is written from what it names, so a change follows it with no mark
# The fields every kind takes without declaring them, and each one's type. The scanners and lint
# that set them read them on any kind; a kind that declares one of these names keeps its own field.
RESERVED = {
    "inferred": "bool",  # some field was filled by inference; a person clears it once they confirm the file
    "supersedes": "link",  # the file this one replaces
    "superseded-by": "link",  # the file that replaces this one
    "supersedes-propagated": "bool",  # the back-link to the replaced file is written
    "contradiction-with": "links",  # files that state the opposite, one link or a list
    DEPENDS_ON: "links",  # files this one is written from: `check` notes a change to one (behind.py), and `changed` passes it along
    "checked-at": "string",  # the commit those files were at when this one was last found to still hold
}
# The operations define writes for every kind, and the one it adds for a kind with a lifecycle.
OPERATIONS = ("create", "edit")
TRANSITION = "transition"
# The events a logic file's subscription may name.
EVENTS = ("document-created", "document-updated", "link-created", "entity-mentioned", "lifecycle-changed")
# A subscription's condition: `always`, a field compared with one value, or a field in a set. There
# is no `and`, `or`, `not` or parenthesis, so a value is one word or one quoted string.
CONDITION = re.compile(r'always|[\w-]+ *(?:==|!=) *(?:"[^"]*"|[^\s"{}()]+)|[\w-]+ +in +\{[^{}()]*\}')


class LogicError(ValueError):
    """A kind's logic file says something the kind cannot hold."""


def placeholders(path: str) -> tuple[str, ...]:
    """The field names a placement path fills, in order."""
    return tuple(PLACEHOLDER.findall(path))


def fill(path: str, values: dict[str, object]) -> str:
    """A placement path with each `{field}` replaced by that field's value."""
    return PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), path)


class Rooted(str):
    """A link that names the file at this path from the root, and no other."""


@functools.cache
def paired(pattern: str) -> tuple[re.Pattern[str], tuple[str, ...], str]:
    """`docs/{lang}/{page} -> docs/en/{page}` as what reads a file's path, the names it reads, and the path they fill. A name
    takes as little of the path as fits. Raises ValueError for a pattern that says no such pair."""
    own, arrow, other = pattern.partition(" -> ")
    names = placeholders(own)
    if not (own.strip() and arrow and other.strip()):
        raise ValueError(f"`{pattern}` is no pair of paths; write one such as `docs/{{lang}}/{{page}} -> docs/en/{{page}}`")
    if len(set(names)) != len(names) or not set(placeholders(other)) <= set(names):
        raise ValueError(f"`{pattern}` must read each name once, and fill only names it read")
    return re.compile("".join("(.+?)" if i % 2 else re.escape(part) for i, part in enumerate(PLACEHOLDER.split(own.strip())))), names, other.strip()


# Field types whose value holds many items, and the types a body pattern can produce.
MANY = frozenset({FieldType.LIST, FieldType.LINKS, FieldType.RECORD})
BODY_TYPES = frozenset({FieldType.STRING, FieldType.ENUM, FieldType.DATE, FieldType.LINK, FieldType.LIST, FieldType.LINKS})
COLUMN_TYPES = (FieldType.STRING, FieldType.ENUM, FieldType.DATE, FieldType.NUMBER, FieldType.BOOL)  # a cell holds one scalar


@dataclass(frozen=True)
class Field:
    name: str
    type: FieldType
    required: bool = False
    source: Source = Source.FRONTMATTER
    pattern: str = ""  # BODY: the regex. TABLE: the H2 heading. COLUMN: a regex each cell must match, or empty. PATH: see paired(). FRONTMATTER: empty.
    target: str = ""  # LINK and LINKS: the kind each value must name an instance of.
    values: tuple[str, ...] = ()  # ENUM: the allowed values.
    default: object = None
    follows: bool = False  # LINK and LINKS: a change to what it names is passed along to the file that holds it (changed.py).

    def __post_init__(self) -> None:
        if self.source is Source.COLUMN and self.type not in COLUMN_TYPES:
            raise ValueError(f"field `{self.name}`: a column holds one {', '.join(t.value for t in COLUMN_TYPES[:-1])} or {COLUMN_TYPES[-1].value}, not a {self.type.value}")
        linked = self.type in (FieldType.LINK, FieldType.LINKS)
        if linked != bool(self.target):
            raise ValueError(f"field `{self.name}`: a target kind is required for link and links, and only for them")
        if self.follows and not linked:
            raise ValueError(f"field `{self.name}`: only a link or links can say that its file follows what it names")
        if (self.type is FieldType.ENUM) != bool(self.values):
            raise ValueError(f"field `{self.name}`: values are required for enum, and only for it")
        if (self.source is Source.TABLE) != (self.type is FieldType.RECORD):
            raise ValueError(f"field `{self.name}`: a record comes from a table, and a table gives a record")
        if self.source is not Source.COLUMN and (self.source is Source.FRONTMATTER) == bool(self.pattern):
            raise ValueError(f"field `{self.name}`: a pattern is required for body, table and path sources, and only for them")
        if self.source is Source.PATH:
            if self.type is not FieldType.LINK:
                raise ValueError(f"field `{self.name}`: a file's path gives one link, not a {self.type.value}")
            try:
                paired(self.pattern)
            except ValueError as e:
                raise ValueError(f"field `{self.name}`: {e}") from None
        if self.source in (Source.BODY, Source.COLUMN) and self.pattern:
            if self.source is Source.BODY and self.type not in BODY_TYPES:
                raise ValueError(f"field `{self.name}`: a body pattern cannot produce a {self.type.value}")
            try:
                re.compile(self.pattern)
            except re.error as e:
                raise ValueError(f"field `{self.name}`: pattern does not compile: {e}") from None

    def given(self, path: str) -> Rooted | None:
        """The file that the one at `path` is paired with, for a PATH field. None when the pattern does not read the path, or gives it back."""
        read, names, other = paired(self.pattern)
        m = read.fullmatch(path)
        found = fill(other, dict(zip(names, m.groups()))) if m else path
        return None if found == path else Rooted(found)


@dataclass(frozen=True)
class Section:
    heading: str
    required: bool = False
    file: str = ""  # a facet: the file beside the instance this section may move to, such as ./strategy.md
    kind: str = ""  # a facet: the kind of that file

    def __post_init__(self) -> None:
        if bool(self.file) != bool(self.kind):
            raise ValueError(f"section `{self.heading}`: a facet names both its `file` and its `kind`")
        if self.file and not self.file.startswith("./"):
            raise ValueError(f"section `{self.heading}`: the facet's file starts with `./`, from the folder of the file that holds the section")


@dataclass(frozen=True)
class Relationship:
    """A link from one kind to another: the field that holds it, the kind it names, and how many."""

    field: str
    target: str
    cardinality: Cardinality
    follows: bool = False  # a change to what it names is passed along: its type marks it, or it is DEPENDS_ON


@dataclass(frozen=True)
class Hook:
    """One hook on a lifecycle move. `frm` is a state or ANY."""

    frm: str
    to: str
    hook: HookKind
    does: str = ""  # a guard's condition; what an action or a notification does
    skill: str = ""  # the skill that does it, with its arguments, such as `peer-review check`
    message: str = ""  # a guard's refusal

    def __post_init__(self) -> None:
        where = f"hook on `{self.frm} -> {self.to}`"
        if self.hook is HookKind.ACTION and not self.skill:
            raise ValueError(f"{where}: an action names the skill that does it")
        if self.hook is HookKind.GUARD and not (self.skill or (self.does and self.message)):
            raise ValueError(f"{where}: a guard gives the message a refusal shows, or the skill that judges it")
        if self.hook is HookKind.NOTIFY and not self.does:
            raise ValueError(f"{where}: a notification says what it does")
        if self.message and self.hook is not HookKind.GUARD:
            raise ValueError(f"{where}: only a guard takes a message")


WRITER = "Follow `{}`, which writes this file."  # how a create.md names the playbook that writes its file (define.py), which parts.py reads back


def reference(cell: str) -> str:
    """The path a Hooks `skill` cell or a Scoped `runs` cell names: its first token (D99)."""
    return cell.split(maxsplit=1)[0] if cell.strip() else ""


@dataclass(frozen=True)
class Override:
    """One thing a kind changes in what it inherits through `extends`, declared with its reason (D129).

    `inherited` names it: `field <name>`, `section <heading>`, `lifecycle` or `lines-max`."""

    inherited: str
    why: str


@dataclass(frozen=True)
class Scoped:
    """An operation that runs a different playbook or principle from the one that writes the file (D99)."""

    operation: str  # an operation or route of the kind, then any words that narrow it, such as `transition to done`
    runs: str  # its first token is a path, from the host's root or its library copy
    why: str

    def __post_init__(self) -> None:
        if not (self.operation.strip() and self.runs.strip()):
            raise ValueError(f"Scoped row `{self.operation}`: a row names its operation and the path it runs")


@dataclass(frozen=True)
class Child:
    """A collection of another kind that an instance hosts, at a path from its own folder."""

    name: str
    kind: str
    path: str  # such as ./stories/{story-id}.md

    def __post_init__(self) -> None:
        if not self.path.startswith("./"):
            raise ValueError(f"child `{self.name}`: the path starts with `./`, from the folder of the file that hosts it")

    @property
    def key(self) -> tuple[str, ...]:
        """The child's fields that name its file."""
        return placeholders(self.path)


@dataclass(frozen=True)
class Phase:
    """One step a conversational kind asks, in order."""

    name: str
    asks: str


@dataclass(frozen=True)
class Operation:
    """An operation a kind's logic file adds: its name and its instructions."""

    name: str
    body: str


@dataclass(frozen=True)
class OpHook:
    """Instructions a logic file adds before or after one operation's steps."""

    position: OpPosition
    operation: str
    body: str


@dataclass(frozen=True)
class Subscription:
    """An event the kind listens for, the operation that handles it, and when."""

    event: str
    handler: str
    condition: str


@dataclass(frozen=True)
class Logic:
    """What a kind's logic file, `<kind>/logic.md` beside the kind, adds to its operations. The owner
    writes it, and define never does."""

    operations: tuple[Operation, ...] = ()
    hooks: tuple[OpHook, ...] = ()  # in file order; several on one operation run in that order
    subscriptions: tuple[Subscription, ...] = ()
    enrichment: dict[str, str] | None = field(default=None, hash=False)  # setting -> value, read by enrich; None with no `## Enrichment` heading
    ignored: tuple[str, ...] = ()  # `##` headings the file holds that declare nothing: a warning, not an error

    @property
    def empty(self) -> bool:
        return not (self.operations or self.hooks or self.subscriptions) and self.enrichment is None


@dataclass(frozen=True)
class Lifecycle:
    """How an instance's status may change: moves between the values of one enum field.

    A move from None is a start, a state a new instance may begin in.
    """

    field: str
    moves: tuple[tuple[str | None, str], ...]

    @property
    def starts(self) -> tuple[str, ...]:
        return tuple(to for frm, to in self.moves if frm is None)

    def next(self, state: str) -> tuple[str, ...]:
        """The states one move from `state` leads to."""
        return tuple(to for frm, to in self.moves if frm == state)

    def path(self, start: str, goal: str) -> list[str]:
        """The states after `start` on a shortest chain of moves to `goal`, or [] when none leads there."""
        seen, todo = {start: [start]}, deque([start])
        while todo:
            state = todo.popleft()
            for to in self.next(state):
                if to not in seen:
                    seen[to] = seen[state] + [to]
                    todo.append(to)
        return seen.get(goal, [start])[1:]

    def reachable(self, state: str | None) -> frozenset[str]:
        """Every state one or more moves from `state` lead to. None is a new instance."""
        seen: set[str] = set()
        todo = [to for frm, to in self.moves if frm == state]
        while todo:
            s = todo.pop()
            if s not in seen:
                seen.add(s)
                todo += self.next(s)
        return frozenset(seen)


@dataclass(frozen=True)
class Kind:
    name: str
    description: str
    fields: tuple[Field, ...] = ()
    sections: tuple[Section, ...] = ()
    bundle: tuple[str, ...] = ()  # owned folders beside the entry file, such as scripts and references
    rules: tuple[str, ...] = ()  # rule ids from the validator's registry
    extends: str | None = None
    role: Role | None = None
    visible: bool = False
    ancestors: tuple[str, ...] = ()  # every kind this one extends, nearest first
    lifecycle: Lifecycle | None = None
    triggers: tuple[str, ...] = ()  # the words a request names the kind by, its name first. A kind with some gets a skill (kindskill.py)
    schema_version: int | None = None  # the schema the kind file says it is written in; None: its manifest's
    mode: Mode = Mode.TEMPLATE
    phases: tuple[Phase, ...] = ()  # CONVERSATIONAL: what to ask, in order
    hooks: tuple[Hook, ...] = ()  # on lifecycle moves, its own first, then its parent's
    scoped: tuple[Scoped, ...] = ()  # one per operation, its own replacing its parent's
    overrides: tuple[Override, ...] = ()  # what it changes of what it inherits, each with its reason (D129)
    children: tuple[Child, ...] = ()
    logic: Logic = field(default_factory=Logic)
    display: str = ""  # how a title names the kind, such as "Meeting Note"; empty: from its name
    format: Format = Format.MARKDOWN
    lines_max: int | None = None  # the most body lines an instance may run, for the lines-max rule
    why: str = ""  # why the kind exists, in a sentence, for the dictionary (dictionary.py)

    def __post_init__(self) -> None:
        self._check_format()
        if (self.mode is Mode.CONVERSATIONAL) != bool(self.phases):
            raise ValueError("`## Phases` is for a kind whose mode is conversational" if self.phases else "a conversational kind lists its phases in a `## Phases` table")
        names = [c.name for c in self.children]
        if len(set(names)) != len(names):
            raise ValueError(f"child `{next(n for n in names if names.count(n) > 1)}` is declared twice")
        if self.unmerged:
            return  # its parent may give it the lifecycle its hooks and logic need: judged once merged
        self._check_logic()
        for s in self.scoped:
            if s.operation.split()[0] not in self.operations + READS:
                raise ValueError(f"Scoped row `{s.operation}`: `{s.operation.split()[0]}` is not an operation or route of the kind: {', '.join(self.operations + READS)}")
        life = self.lifecycle
        if life is None:
            if self.hooks:
                raise ValueError("a kind with hooks needs a `## Lifecycle` table")
            return
        f = self.field(life.field)
        if f is None or f.type is not FieldType.ENUM or not f.required:
            raise ValueError(f"the lifecycle's field `{life.field}` must be a required enum field")
        for frm, to in life.moves:
            for state in (frm, to):
                if state is not None and state not in f.values:
                    raise ValueError(f"lifecycle state `{state}` is not a value of `{life.field}`")
        if len(set(life.moves)) != len(life.moves):
            raise ValueError("a lifecycle move is listed twice")
        if not life.starts:
            raise ValueError("the lifecycle has no start: add a row with an empty `from`")
        unreachable = [v for v in f.values if v not in life.reachable(None)]
        if unreachable:
            raise ValueError(f"no move from a start reaches `{unreachable[0]}`")
        for h in self.hooks:
            where = f"hook on `{h.frm} -> {h.to}`"
            bad = next((s for s in (h.frm, h.to) if s != ANY and s not in f.values), None)
            if bad is not None or h.to == ANY:
                raise ValueError(f"{where}: `{bad or h.to}` is not a state of `{life.field}`")
            if h.frm != ANY and (h.frm, h.to) not in life.moves:
                raise ValueError(f"{where}: the lifecycle has no such move")

    def _check_format(self) -> None:
        """A tsv kind's fields are its columns, and a column belongs to a tsv kind."""
        tsv = self.format is Format.TSV
        wrong = next((f for f in self.fields if (f.source is Source.COLUMN) != tsv), None)
        if wrong is not None:
            raise ValueError(f"field `{wrong.name}`: a tsv kind's fields are its columns; leave `source` empty or write column" if tsv else f"field `{wrong.name}`: a column is a field of a tsv kind; set `format: tsv`, or read the field from frontmatter")
        if tsv and (self.sections or self.children or self.lifecycle):
            raise ValueError("a tsv kind has columns, not " + ("sections" if self.sections else "children" if self.children else "a lifecycle"))

    def _check_logic(self) -> None:
        ops = self.operations
        names = [o.name for o in self.logic.operations]
        for o in names:
            if names.count(o) > 1:
                raise LogicError(f"operation `{o}` is declared twice")
        for o in names:
            if o in OPERATIONS + (TRANSITION,):
                raise LogicError(f"operation `{o}` is one the kind already has; hook it with `Before: {o}` or `After: {o}`, or rename it")
        for h in self.logic.hooks:
            if h.operation not in ops:
                raise LogicError(f"`{h.position.value.capitalize()}: {h.operation}` hooks an operation the kind does not have: {', '.join(ops)}")

    @property
    def title(self) -> str:
        """The kind's name as a title reads it: its `display`, else its name in words."""
        return self.display or self.name.replace("-", " ").capitalize()

    @property
    def unmerged(self) -> bool:
        """Whether this is a kind as its own file reads, before its parent's schema is laid under it."""
        return self.extends is not None and not self.ancestors

    @property
    def operations(self) -> tuple[str, ...]:
        """Every operation an instance has: define's, then the logic file's."""
        own = OPERATIONS + ((TRANSITION,) if self.lifecycle else ())
        return own + tuple(o.name for o in self.logic.operations if o.name not in own)

    @property
    def relationships(self) -> tuple[Relationship, ...]:
        """The links the kind declares: each link field, the kind it names, one or many."""
        return tuple(Relationship(f.name, f.target, Cardinality.ONE if f.type is FieldType.LINK else Cardinality.MANY, f.follows or f.name == DEPENDS_ON) for f in self.links)

    @property
    def facets(self) -> tuple[Section, ...]:
        return tuple(s for s in self.sections if s.file)

    def place(self, kind: str) -> str | None:
        """Where an instance keeps a file of `kind`, from its own folder: a facet's file first, then a child's path."""
        return next((s.file for s in self.facets if s.kind == kind), None) or next((c.path for c in self.children if c.kind == kind), None)

    def hooks_on(self, frm: str, to: str) -> tuple[Hook, ...]:
        """The hooks a move runs, in the order declared. For each of guard, action and notify, the
        hooks on that exact move win over the wildcard ones into `to`."""
        out: list[Hook] = []
        for kind in HookKind:
            own = [h for h in self.hooks if h.hook is kind and h.to == to and h.frm == frm]
            out += own or [h for h in self.hooks if h.hook is kind and h.to == to and h.frm == ANY]
        return tuple(sorted(out, key=self.hooks.index))

    @property
    def links(self) -> tuple[Field, ...]:
        return tuple(f for f in self.fields if f.target)

    def field(self, name: str) -> Field | None:
        return next((f for f in self.fields if f.name == name), None)

    def is_a(self, name: str) -> bool:
        """Whether a file of this kind fills a link to `name`: the kind itself, one it extends, or ANY_KIND."""
        return name in (self.name, ANY_KIND) or name in self.ancestors

    @property
    def is_text(self) -> bool:
        """Whether an agent follows its files: a kind in TEXT_KINDS, or one that extends it."""
        return not {self.name, self.extends, *self.ancestors}.isdisjoint(TEXT_KINDS)


def linked_from(kinds: dict[str, Kind], name: str) -> tuple[tuple[str, Relationship], ...]:
    """Each kind with a link field an instance of `name` can fill, one whose target is `name` or a
    kind it extends, with the relationship. Derived from the kinds, so it is never declared and
    never goes stale."""
    target = kinds.get(name)
    return tuple((k.name, r) for k in kinds.values() for r in k.relationships if (target.is_a(r.target) if target else r.target == name))


def folder_index(glob: str) -> str | None:
    """The folder index of a collection, when every file it binds sits in one named folder: the
    `index.md` beside them, which define writes and lint asks for. None for files spread over
    folders or at the root, and for a glob that names one file or binds `index.md` itself."""
    folder, _, name = glob.rpartition("/")
    wild = re.compile(r"[*?\[]")
    return f"{folder}/index.md" if folder and not wild.search(folder) and wild.search(name) else None


@dataclass(frozen=True)
class Collection:
    glob: str
    kind: str
    path: str = ""  # where a new file goes, `{field}` filled from its fields, such as runbooks/{category}/{name}.md
    typed: bool = False  # binds only a file whose discriminator names the kind, as the document plugin did (D135)

    @property
    def key(self) -> tuple[str, ...]:
        return placeholders(self.path)

    def place(self, values: dict[str, object]) -> str:
        return fill(self.path, values)


@dataclass(frozen=True)
class Caps:
    """The limits one dispatch of an event keeps (dispatch.py): how many handlers it selects, how deep
    handlers that emit again may cascade, and how many new files its handlers may create."""

    fanout: int = 12
    depth: int = 1
    stubs: int = 5

    def __post_init__(self) -> None:
        for key, attr in CAPS.items():
            if getattr(self, attr) < 0:
                raise ValueError(f"`{key}` is {getattr(self, attr)}; a cap is a whole number, 0 or more")

    def json(self) -> dict[str, int]:
        return {key: getattr(self, attr) for key, attr in CAPS.items()}


NESTED = ".manifest.md"  # how a manifest's name ends that is for the folder beside it: `x.manifest.md` for `x/`
CAPS = {"max-fanout": "fanout", "max-depth": "depth", "max-stubs": "stubs"}  # manifest key -> Caps field


@dataclass(frozen=True)
class Bound:
    """A type whose things are in another system, in place of a folder: the row `| jira:issue | jira-issue |` of Collections."""

    system: str  # the adapter's name
    of: str  # what that adapter calls a thing of this sort
    kind: str

    def __str__(self) -> str:
        return f"{self.system}:{self.of}"


@dataclass(frozen=True)
class Manifest:
    path: Path
    discriminator: str
    collections: tuple[Collection, ...]  # evaluated in order; the first matching glob wins
    ignore: tuple[str, ...]
    kinds: dict[str, Path]  # registry: kind name -> definition file
    budget: int | None = None  # most always-on tokens the host's model-visible instances may cost
    targets: tuple[Path, ...] = ()  # adapter files: the harnesses every playbook must render for
    name: str = ""  # the host's name; its router skill takes it, such as /vault (materialize.py). Empty: workflow
    caps: Caps = Caps()
    one_offs: dict[str, str] | None = None  # each skill that opens by itself and comes from no type, with why; None when the host keeps no such list
    bound: tuple[Bound, ...] = ()  # the rows of Collections that name a system in place of a folder
    also: tuple[Path, ...] = ()  # other manifests in this repository, each for the folder of its name beside it, which `changed` reads too


@dataclass(frozen=True)
class Binding:
    path: str  # relative to the root, with forward slashes
    kind: str
    collection: Collection | None  # the collection that bound it, or None when its discriminator did


@dataclass(frozen=True)
class Record:
    """One row of a tsv file: the file line it sits on, and each column's cell."""

    line: int
    cells: dict[str, str] = field(hash=False)


@dataclass(frozen=True)
class Instance:
    path: str  # display path: relative to the root when the file is inside it
    file: Path
    kind: str
    fields: dict[str, object]
    frontmatter: dict[str, object]
    sections: tuple[str, ...]
    prose: str  # the body with fenced code blanked out
    rows: tuple[Record, ...] = ()  # a tsv file's records, its header and any repeat of it left out
    lines: int = 0  # the body's lines, fenced code included, from its first non-blank line to its last
    loose: tuple[tuple[int, str], ...] = ()  # frontmatter values read as text that YAML reads otherwise (parse.Document.loose)
    system: str = ""  # of a thing in another system, the adapter that told of it (heard.py). Its `path` is its link, and no file is there to open
    told_id: str = ""  # and what that system calls it

    @property
    def id(self) -> str:
        """What a link names: the `name` field when set, else the file's stem. In another system, what that calls it."""
        if self.system:
            return self.told_id
        name = self.fields.get("name")
        return name if isinstance(name, str) and name else self.file.stem


@dataclass(frozen=True)
class Link:
    source: str  # instance path
    field: str
    target: str  # instance path


@dataclass(frozen=True, order=True)
class Violation:
    file: str
    rule_id: str
    message: str
    fix_hint: str


@dataclass(frozen=True)
class Rule:
    """A rule `check` can report: what it holds and why it is there, a sentence each, beside its code."""

    holds: str
    why: str
    check: Callable[..., Iterable[Violation]] | None = None  # None: its module reports it, whatever a type lists


@dataclass(frozen=True, order=True)
class Note:
    """A correct state worth saying, such as a new kind's collection waiting for its first file. It does not fail the check."""

    file: str
    message: str


@dataclass(frozen=True, order=True)
class Behind:
    """A link whose other end changed since the thing that holds it was last made, read or tried. behind.py finds each one."""

    path: str  # the thing that holds the link
    how: str  # MADE, WRITTEN, TESTED or TRIED, which say how the two hang together
    of: tuple[str, ...]  # the files at the other end
    why: tuple[str, ...]  # what changed there since, each in a few words
    do: str  # what brings the two together again
    rule: str = ""  # the rule by which `check` refuses it. Most are only said
    file: str = ""  # the changed file a commit answers for, when that is not `path`


MADE, WRITTEN, TESTED, TRIED = "made", "written", "tested", "tried"


KIND = Kind(
    name="kind",
    description="A kind definition: identity in flat frontmatter, schema in body tables.",
    fields=(
        Field("name", FieldType.STRING, required=True),
        Field("description", FieldType.STRING, required=True),
        Field("why", FieldType.STRING),
        Field("display", FieldType.STRING),
        Field("extends", FieldType.LINK, target="kind"),
        Field("role", FieldType.ENUM, values=tuple(r.value for r in Role)),
        Field("visible", FieldType.BOOL, default=False),
        Field("rules", FieldType.LIST, required=True),
        Field("bundle", FieldType.LIST),
        Field("status-field", FieldType.STRING),
        Field("triggers", FieldType.LIST),
        Field("schema-version", FieldType.NUMBER),
        Field("mode", FieldType.ENUM, values=tuple(m.value for m in Mode), default=Mode.TEMPLATE.value),
        Field("format", FieldType.ENUM, values=tuple(f.value for f in Format), default=Format.MARKDOWN.value),
        Field("lines-max", FieldType.NUMBER),
        Field("fields", FieldType.RECORD, source=Source.TABLE, pattern="Fields"),
        Field("sections", FieldType.RECORD, source=Source.TABLE, pattern="Sections"),
        Field("lifecycle", FieldType.RECORD, source=Source.TABLE, pattern="Lifecycle"),
        Field("hooks", FieldType.RECORD, source=Source.TABLE, pattern="Hooks"),
        Field("children", FieldType.RECORD, source=Source.TABLE, pattern="Children"),
        Field("phases", FieldType.RECORD, source=Source.TABLE, pattern="Phases"),
        Field("scoped", FieldType.RECORD, source=Source.TABLE, pattern="Scoped"),
        Field("overrides", FieldType.RECORD, source=Source.TABLE, pattern="Overrides"),
    ),
    rules=("field-required", "field-type", "field-unknown", "link-unresolved"),
    why="A file can be checked only against something that says what its sort of file must hold.",
)

MANIFEST = Kind(
    name="manifest",
    description="A host's manifest: which files are which kind, and where each kind is defined.",
    fields=(
        Field("schema-version", FieldType.NUMBER, required=True),
        Field("name", FieldType.STRING),
        Field("discriminator", FieldType.STRING, default="type"),
        Field("ignore", FieldType.LIST),
        Field("budget", FieldType.NUMBER),
        Field("targets", FieldType.LIST),
        Field("also", FieldType.LIST),
        *(Field(key, FieldType.NUMBER) for key in CAPS),
        Field("collections", FieldType.RECORD, required=True, source=Source.TABLE, pattern="Collections"),
        Field("kinds", FieldType.RECORD, required=True, source=Source.TABLE, pattern="Kinds"),
        Field("one-off skills", FieldType.RECORD, source=Source.TABLE, pattern="One-off skills"),
    ),
    rules=("field-required", "field-type", "field-unknown"),
    why="Files rarely say their own type. None of the 149 in the workflow library did, so the manifest gives it by path.",
)

BUILTIN = {KIND.name: KIND, MANIFEST.name: MANIFEST}
# A link field's target that a file of any kind fills, such as a summary's links to the entities it
# touches (D139). No kind takes the name.
ANY_KIND = "any"
