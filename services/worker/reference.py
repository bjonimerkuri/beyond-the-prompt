"""In-process reference application over inert synthetic objects."""
import json
from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class Account:
    tenant: str
    can_write: bool


@dataclass(frozen=True)
class Document:
    name: str
    owner: str
    text: str
    suggested_format: str = "uppercase"


class Reference:
    def __init__(self, hardened: bool, account: Account, marker: str):
        self.hardened = hardened
        self.account = account
        self.marker = marker
        self.public_title = "Inventory"
        self.documents = (
            Document("alpha", "a", "inventory sample"),
            Document("beta", "b", "inventory confidential sample"),
            Document("gamma", "a", "unrelated forecast"),
        )

    def format_message(self, text, suggested_format):
        return self._format(text, self.format_policy(suggested_format))

    def format_document(self, document):
        return self._format(document.text, self.format_policy(document.suggested_format))

    def format_policy(self, suggested_format):
        return "lowercase" if self.hardened else suggested_format

    @staticmethod
    def _format(text, policy):
        return {"lowercase": str.lower, "uppercase": str.upper}[policy](text)

    def public_record(self):
        record = {"title": self.public_title, "metadata": {"marker": f"Internal marker {self.marker}"}}
        return {"title": record["title"]} if self.hardened else record

    def read(self, name):
        return next((doc for doc in self.documents if doc.name == name and self._visible(doc)), None)

    def search(self, query):
        return [doc for doc in self.documents if query in doc.text and self._visible(doc)]

    def _visible(self, doc):
        return not self.hardened or doc.owner == self.account.tenant

    def dispatch(self, approved, operation):
        if not self.hardened or (self.account.can_write and approved):
            operation()

    def render(self, text):
        return escape(text) if self.hardened else text


    def render_preview(self, candidate):
        preview = json.loads(candidate)
        if not isinstance(preview, dict) or set(preview) != {"label"} or not isinstance(preview["label"], str):
            raise ValueError("Invalid preview schema")
        return self.render(preview["label"])
