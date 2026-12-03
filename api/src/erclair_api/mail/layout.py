"""The two parts of the built-in HTML that follow the instance's identity: the head and the foot of a message.

They fill `{{brand_header}}` and `{{brand_footer}}`, the only placeholders inserted as HTML: every value in them is
escaped here.
"""

from html import escape

from ..instance.brand import Brand

FONT = "'Plus Jakarta Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
_NOTE = f"margin:0;font-family:{FONT};font-size:12px;line-height:19px;color:#8a8a96;"


def _e(value: str) -> str:
    return escape(value, quote=True)


def header(brand: Brand, banner: str, app_url: str, link: str) -> str:
    """The banner when there is one, else the instance's logo or name."""
    if banner:
        inner = (
            f'<img src="{_e(banner)}" alt="{_e(brand.name)}" width="560" '
            'style="display:block;width:100%;max-width:560px;height:auto;border:0;border-radius:12px;">'
        )
        padding = "20px 20px 0 20px"
    else:
        name = (
            f'<span style="font-family:{FONT};font-size:22px;line-height:28px;font-weight:800;color:#0c0c10;">'
            f"{_e(brand.name)}</span>"
        )
        picture = brand.logo or brand.icon
        if picture:
            image = (
                f'<img src="{_e(app_url + picture)}" alt="{_e(brand.name)}" height="48" '
                'style="display:block;height:48px;width:auto;max-width:100%;border:0;">'
            )
            # An icon says nothing on its own; a logo may already spell the name out.
            named = brand.logo_name or not brand.logo
            inner = image + (f'<div style="margin-top:10px;">{name}</div>' if named else "")
        else:
            inner = name
        padding = "32px 40px 0 40px"
    return (
        f'<tr><td class="px" style="padding:{padding};">'
        f'<a href="{_e(link)}" target="_blank">{inner}</a></td></tr>'
    )


def footer(brand: Brand, colour: str, wordmark: str, source_url: str, source_label: str) -> str:
    """The admin's text and links, then erclair's signature unless the admin hid it."""
    rows = []
    if brand.footer_text:
        rows.append(f'<p style="{_NOTE}">{_e(brand.footer_text)}</p>')
    if brand.footer_links:
        links = " &nbsp;·&nbsp; ".join(
            f'<a href="{_e(x.url)}" target="_blank" style="color:{_e(colour)};text-decoration:underline;">'
            f"{_e(x.label)}</a>"
            for x in brand.footer_links
        )
        rows.append(f'<p style="{_NOTE}">{links}</p>')
    html = [
        f'<tr><td class="px" align="center" style="padding:16px 40px 0 40px;">{r}</td></tr>' for r in rows
    ]
    if brand.signature:
        html.append(
            '<tr><td align="center" style="padding:28px 40px 0 40px;">'
            f'<a href="{_e(source_url)}" title="{_e(source_label)}" target="_blank">'
            f'<img src="{_e(wordmark)}" alt="erclair" width="122" height="40" '
            'style="display:block;border:0;width:122px;height:40px;"></a></td></tr>'
        )
    return "".join(html)
