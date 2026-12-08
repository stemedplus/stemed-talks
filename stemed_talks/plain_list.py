"""Write the board's listings into index.html as a plain list, so search engines and link
previews see every listing without running the page's script. The script empties the list and
draws the searchable one as soon as it runs, so people see no change.
"""
import html
import re
from typing import Iterable

LIST = re.compile(r'<ol id="list"( class="[^"]*")?></ol>')


def _who(item: dict) -> str:
    sponsors = item.get("sponsors")
    if isinstance(sponsors, list):
        sponsors = ", ".join(sponsors)
    return item.get("sponsor") or sponsors or item.get("provider") or ""


def fill(index_html: str, items: Iterable[dict]) -> str:
    """index_html with its empty <ol id="list"> filled in; unchanged if it has none."""
    e = html.escape
    rows = []
    for item in items:
        title = item.get("title") or item.get("name") or ""
        if not title:
            continue
        link = f'<a href="{e(item["url"])}">{e(title)}</a>' if item.get("url") else e(title)
        extra = " · ".join(x for x in (_who(item), f"Deadline {item['deadline']}" if item.get("deadline") else "") if x)
        rows.append(f"<li>{link}{' · ' + e(extra) if extra else ''}</li>")
    return LIST.sub(lambda m: f'<ol id="list"{m.group(1) or ""}>{"".join(rows)}</ol>', index_html, count=1)
