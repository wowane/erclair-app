"""The built-in HTML of the invitation and password-reset e-mails. All copy comes from placeholders (see `emails.COPY`), so the
same markup serves every language."""

from .layout import FONT, HEADING_FONT

# Not an f-string: the CSS and `{{name}}` placeholders are full of braces. `__FONT__` is replaced below.
_TEMPLATE = """<!DOCTYPE html>
<html lang="{{lang}}" xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="x-apple-disable-message-reformatting">
  <meta name="color-scheme" content="light only">
  <meta name="supported-color-schemes" content="light only">
  <title>{{title}}</title>

  <!--[if mso]>
  <noscript><xml><o:OfficeDocumentSettings><o:PixelsPerInch>96</o:PixelsPerInch></o:OfficeDocumentSettings></xml></noscript>
  <style>* { font-family: Arial, Helvetica, sans-serif !important; }</style>
  <![endif]-->

  <!-- Modern font where the mail client allows it; falls back to the system font elsewhere. -->
  <!--[if !mso]><!-->
  <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <!--<![endif]-->

  <style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    :root { color-scheme:light only; supported-color-schemes:light only; }
    html, body { margin:0 !important; padding:0 !important; width:100% !important; }
    * { -ms-text-size-adjust:100%; -webkit-text-size-adjust:100%; }
    table, td { mso-table-lspace:0pt; mso-table-rspace:0pt; border-collapse:collapse; }
    img { -ms-interpolation-mode:bicubic; border:0; outline:none; text-decoration:none; }
    a { text-decoration:none; }

    .btn:hover { opacity:.9; }

    @media screen and (max-width:600px) {
      .container { width:100% !important; }
      .px { padding-left:24px !important; padding-right:24px !important; }
      .h1 { font-size:27px !important; line-height:33px !important; }
    }

  </style>
</head>

<body class="bg-body" bgcolor="{{page_color}}" style="margin:0;padding:0;background-color:{{page_color}};background-image:linear-gradient({{page_color}},{{page_color}});color:{{ink_color}};">

  <!-- Preview text (shown in the inbox list, hidden in the body) -->
  <div style="display:none;font-size:1px;line-height:1px;max-height:0;max-width:0;opacity:0;overflow:hidden;mso-hide:all;">
    {{intro}}&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;
  </div>

  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="bg-body" bgcolor="{{page_color}}" style="background-color:{{page_color}};background-image:linear-gradient({{page_color}},{{page_color}});">
    <tr>
      <td align="center" style="padding:32px 12px;">

        <!--[if mso]><table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
        <table role="presentation" class="container" width="600" cellpadding="0" cellspacing="0" border="0" style="width:600px;max-width:600px;">

          <!-- Main card -->
          <tr>
            <td class="bg-card" bgcolor="#ffffff" style="background-color:#ffffff;background-image:linear-gradient(#ffffff,#ffffff);border-radius:22px;overflow:hidden;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">

                <!-- Banner, or the instance's logo and name -->
                {{brand_header}}

                <!-- Title and intro -->
                <tr>
                  <td class="px" align="center" style="padding:30px 48px 0 48px;text-align:center;">
                    <h1 class="h1 t-main" style="margin:0 auto;max-width:360px;font-family:__HEADING__;font-size:31px;line-height:37px;font-weight:700;letter-spacing:-0.5px;color:{{ink_color}};">
                      {{heading}}
                    </h1>
                    <p class="t-muted" style="margin:14px 0 0 0;font-family:__FONT__;font-size:16px;line-height:26px;color:{{muted_color}};">
                      {{intro}}
                    </p>
                  </td>
                </tr>

                <!-- Button (bulletproof, Outlook-compatible) -->
                <tr>
                  <td class="px" align="center" style="padding:28px 40px 0 40px;">
                    <!--[if mso]>
                    <v:roundrect xmlns:v="urn:schemas-microsoft-com:vml" xmlns:w="urn:schemas-microsoft-com:office:word" href="{{link}}" style="height:54px;v-text-anchor:middle;width:300px;" arcsize="50%" stroke="f" fillcolor="{{accent_color}}">
                      <w:anchorlock/>
                      <center style="color:{{accent_text_color}};font-family:Arial,sans-serif;font-size:16px;font-weight:bold;">{{action}}</center>
                    </v:roundrect>
                    <![endif]-->
                    <!--[if !mso]><!-->
                    <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center">
                      <tr>
                        <td class="btn" align="center" style="background-color:{{accent_color}};border-radius:999px;">
                          <a href="{{link}}" target="_blank" style="display:inline-block;padding:17px 34px;font-family:__FONT__;font-size:16px;line-height:20px;font-weight:700;color:{{accent_text_color}};text-decoration:none;border-radius:999px;">
                            {{action}}&nbsp;&nbsp;&rarr;
                          </a>
                        </td>
                      </tr>
                    </table>
                    <!--<![endif]-->
                  </td>
                </tr>

                <!-- Highlights -->
                <tr>
                  <td style="padding:32px 24px 0 24px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-top:1px solid {{line_color}};">
                      <tr>
                        <td width="33%" align="center" valign="top" style="padding:22px 4px 0 4px;text-align:center;">
                          <div class="t-main" style="font-family:__HEADING__;font-size:17px;line-height:22px;font-weight:700;color:{{ink_color}};">{{step1_title}}</div>
                          <div class="t-muted" style="font-family:__FONT__;font-size:13px;line-height:19px;color:{{muted_color}};">{{step1_text}}</div>
                        </td>
                        <td width="33%" align="center" valign="top" style="padding:22px 4px 0 4px;text-align:center;">
                          <div class="t-main" style="font-family:__HEADING__;font-size:17px;line-height:22px;font-weight:700;color:{{ink_color}};">{{step2_title}}</div>
                          <div class="t-muted" style="font-family:__FONT__;font-size:13px;line-height:19px;color:{{muted_color}};">{{step2_text}}</div>
                        </td>
                        <td width="33%" align="center" valign="top" style="padding:22px 4px 0 4px;text-align:center;">
                          <div class="t-main" style="font-family:__HEADING__;font-size:17px;line-height:22px;font-weight:700;color:{{ink_color}};">{{step3_title}}</div>
                          <div class="t-muted" style="font-family:__FONT__;font-size:13px;line-height:19px;color:{{muted_color}};">{{step3_text}}</div>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>

                <!-- Fallback link -->
                <tr>
                  <td class="px" align="center" style="padding:30px 40px 30px 40px;text-align:center;">
                    <p class="t-muted" style="margin:0;font-family:__FONT__;font-size:12px;line-height:19px;color:{{muted_color}};">
                      {{fallback}}<br>
                      <a href="{{link}}" target="_blank" style="color:{{link_color}};text-decoration:underline;word-break:break-all;">{{link}}</a>
                    </p>
                  </td>
                </tr>

              </table>
            </td>
          </tr>

          <!-- Validity -->
          <tr>
            <td class="px" align="center" style="padding:22px 30px 0 30px;">
              <p class="t-muted" style="margin:0;font-family:__FONT__;font-size:12px;line-height:19px;color:{{muted_color}};">
                {{expiry}}<br>{{ignore}}
              </p>
            </td>
          </tr>
          <!-- Your footer text and links, and the signature -->
          {{brand_footer}}

        </table>
        <!--[if mso]></td></tr></table><![endif]-->

      </td>
    </tr>
  </table>
</body>
</html>
"""


def _filled(template: str) -> str:
    return template.replace("__FONT__", FONT).replace("__HEADING__", HEADING_FONT)


INVITATION_TEMPLATE = _filled(_TEMPLATE)

# The reset e-mail keeps the invitation's look and swaps the highlights for a reminder of the login
# (people sign in with it, not with their address, and forget it as often as the password).
_HIGHLIGHTS = "<!-- Highlights -->"
_FALLBACK = "<!-- Fallback link -->"
_LOGIN = """<!-- Login reminder -->
                <tr>
                  <td style="padding:32px 24px 0 24px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-top:1px solid {{line_color}};">
                      <tr>
                        <td align="center" style="padding:22px 4px 0 4px;text-align:center;">
                          <div class="t-muted" style="font-family:__FONT__;font-size:13px;line-height:19px;color:{{muted_color}};">{{login_label}}</div>
                          <div class="t-main" style="font-family:__HEADING__;font-size:17px;line-height:24px;font-weight:700;color:{{ink_color}};word-break:break-all;">{{login}}</div>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>

                """
_start, _end = _TEMPLATE.index(_HIGHLIGHTS), _TEMPLATE.index(_FALLBACK)
RESET_TEMPLATE = _filled(_TEMPLATE[:_start] + _LOGIN + _TEMPLATE[_end:])
# Neither the highlights nor the login: a message that only asks to follow its link.
PLAIN_TEMPLATE = _filled(_TEMPLATE[:_start] + _TEMPLATE[_end:])
