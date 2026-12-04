"""The two parts of the built-in HTML that follow the instance's identity: the head and the foot of a message.

They fill `{{brand_header}}` and `{{brand_footer}}`, the only placeholders inserted as HTML: every value in them is
escaped here.
"""

from html import escape

from ..instance.brand import Brand
from ..instance.themes import MailColors

FONT = "'Plus Jakarta Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
HEADING_FONT = "'Outfit'," + FONT


def _e(value: str) -> str:
    return escape(value, quote=True)


def _note(colours: MailColors) -> str:
    return f"margin:0;font-family:{FONT};font-size:12px;line-height:19px;color:{_e(colours.muted)};"


def header(brand: Brand, banner: str, app_url: str, link: str, colours: MailColors) -> str:
    """The banner when there is one, else the instance's logo or name."""
    if banner:
        inner = (
            f'<img src="{_e(banner)}" alt="{_e(brand.name)}" width="560" '
            'style="display:block;width:100%;max-width:560px;height:auto;border:0;border-radius:14px;">'
        )
        padding = "20px 20px 0 20px"
    else:
        name = (
            f'<span style="font-family:{HEADING_FONT};font-size:22px;line-height:28px;font-weight:700;'
            f'color:{_e(colours.ink)};">'
            f"{_e(brand.name)}</span>"
        )
        picture = brand.logo or brand.icon
        if picture:
            image = (
                f'<img src="{_e(app_url + picture)}" alt="{_e(brand.name)}" height="48" '
                'style="display:block;height:48px;width:auto;max-width:100%;margin:0 auto;border:0;">'
            )
            # An icon says nothing on its own; a logo may already spell the name out.
            named = brand.logo_name or not brand.logo
            inner = image + (f'<div style="margin-top:10px;">{name}</div>' if named else "")
        else:
            inner = name
        padding = "32px 40px 0 40px"
    return (
        f'<tr><td class="px" align="center" style="padding:{padding};text-align:center;">'
        f'<a href="{_e(link)}" target="_blank">{inner}</a></td></tr>'
    )


def footer(brand: Brand, colours: MailColors, wordmark: str, source_url: str, source_label: str) -> str:
    """The admin's text and links, then erclair's signature unless the admin hid it: its wordmark, or the source
    link in words when there is none to show."""
    note = _note(colours)
    link_style = f"color:{_e(colours.link)};text-decoration:underline;"
    rows = []
    if brand.footer_text:
        rows.append(f'<p style="{note}">{_e(brand.footer_text)}</p>')
    if brand.footer_links:
        links = " &nbsp;·&nbsp; ".join(
            f'<a href="{_e(x.url)}" target="_blank" style="{link_style}">{_e(x.label)}</a>'
            for x in brand.footer_links
        )
        rows.append(f'<p style="{note}">{links}</p>')
    if brand.signature and not wordmark:
        rows.append(
            f'<p style="{note}"><a href="{_e(source_url)}" target="_blank" '
            f'style="color:{_e(colours.muted)};text-decoration:underline;">{_e(source_label)}</a></p>'
        )
    html = [
        f'<tr><td class="px" align="center" style="padding:16px 40px 0 40px;">{r}</td></tr>' for r in rows
    ]
    if brand.signature and wordmark:
        html.append(
            '<tr><td align="center" style="padding:28px 40px 0 40px;">'
            f'<a href="{_e(source_url)}" title="{_e(source_label)}" target="_blank">'
            f'<img src="{_e(wordmark)}" alt="erclair" width="122" height="40" '
            'style="display:block;border:0;width:122px;height:40px;"></a></td></tr>'
        )
    return "".join(html)
