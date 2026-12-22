"""What the program can do and plugins can add to: one list for every kind of thing.

The built-in sources are registered here in the same way as those of plugins. Every item remembers its
owner, so everything a plugin has added goes away at once when it is switched off.
The module does not import anything of the program.
"""


class Item:
    """One thing that was added: its fields are the keyword arguments of add()."""

    def __init__(self, owner, **fields):
        self.owner = owner              # a Plugin, or None for what is built in
        self.__dict__.update(fields)

    def __repr__(self):
        return "Item(%s)" % ", ".join("%s=%r" % kv for kv in sorted(self.__dict__.items()))


class Registry:
    KINDS = ("sources", "dictionaries", "commands", "exports", "formats", "events")

    def __init__(self):
        for kind in self.KINDS:
            setattr(self, kind, [])

    def add(self, kind, owner=None, **fields):
        item = Item(owner, **fields)
        getattr(self, kind).append(item)
        return item

    def drop(self, owner):
        """Forget everything that was added by a plugin."""
        for kind in self.KINDS:
            setattr(self, kind, [i for i in getattr(self, kind) if i.owner is not owner])

    def format_for(self, name):
        """The format of a plugin that takes a file with this name, or None."""
        low = name.lower()
        return next((f for f in self.formats if low.endswith(f.extensions)), None)

    def extensions(self):
        return tuple(e for f in self.formats for e in f.extensions)


registry = Registry()
