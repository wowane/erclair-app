"""The built-in HTML of the invitation and password-reset e-mails. All copy comes from placeholders (see `emails.COPY`), so the
same markup serves every language."""

from .layout import FONT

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
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <!--<![endif]-->

  <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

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
      .h1 { font-size:24px !important; line-height:32px !important; }
      .step { display:block !important; width:100% !important; padding:0 0 14px 0 !important; }
    }

  </style>
</head>

<body class="bg-body" bgcolor="#f3f3f5" style="margin:0;padding:0;background-color:#f3f3f5;background-image:linear-gradient(#f3f3f5,#f3f3f5);color:#0c0c10;">

  <!-- Preview text (shown in the inbox list, hidden in the body) -->
  <div style="display:none;font-size:1px;line-height:1px;max-height:0;max-width:0;opacity:0;overflow:hidden;mso-hide:all;">
    {{intro}}&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;
  </div>

  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="bg-body" bgcolor="#f3f3f5" style="background-color:#f3f3f5;background-image:linear-gradient(#f3f3f5,#f3f3f5);">
    <tr>
      <td align="center" style="padding:40px 12px;">

        <!--[if mso]><table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
        <table role="presentation" class="container" width="600" cellpadding="0" cellspacing="0" border="0" style="width:600px;max-width:600px;">

          <!-- Main card -->
          <tr>
            <td class="bg-card border" bgcolor="#ffffff" style="background-color:#ffffff;background-image:linear-gradient(#ffffff,#ffffff);border:1px solid #e7e7ec;border-radius:20px;overflow:hidden;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">

                <!-- Banner, or the instance's logo and name -->
                {{brand_header}}

                <!-- Title and intro -->
                <tr>
                  <td class="px" style="padding:32px 40px 0 40px;">
                    <h1 class="h1 t-main" style="margin:0;font-family:__FONT__;font-size:28px;line-height:36px;font-weight:800;letter-spacing:-0.6px;color:#0c0c10;">
                      {{heading}}
                    </h1>
                    <p class="t-muted" style="margin:14px 0 0 0;font-family:__FONT__;font-size:16px;line-height:26px;color:#52525e;">
                      {{intro}}
                    </p>
                  </td>
                </tr>

                <!-- Button (bulletproof, Outlook-compatible) -->
                <tr>
                  <td class="px" style="padding:28px 40px 0 40px;">
                    <!--[if mso]>
                    <v:roundrect xmlns:v="urn:schemas-microsoft-com:vml" xmlns:w="urn:schemas-microsoft-com:office:word" href="{{link}}" style="height:52px;v-text-anchor:middle;width:260px;" arcsize="25%" stroke="f" fillcolor="{{button_color}}">
                      <w:anchorlock/>
                      <center style="color:#ffffff;font-family:Arial,sans-serif;font-size:16px;font-weight:bold;">{{action}}</center>
                    </v:roundrect>
                    <![endif]-->
                    <!--[if !mso]><!-->
                    <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td class="btn" style="background-color:{{button_color}};border-radius:12px;">
                          <a href="{{link}}" target="_blank" style="display:inline-block;padding:16px 28px;font-family:__FONT__;font-size:16px;line-height:20px;font-weight:700;color:#ffffff;text-decoration:none;border-radius:12px;">
                            {{action}}&nbsp;&nbsp;&rarr;
                          </a>
                        </td>
                      </tr>
                    </table>
                    <!--<![endif]-->
                  </td>
                </tr>

                <!-- Expiry -->
                <tr>
                  <td class="px" style="padding:16px 40px 0 40px;">
                    <p class="t-muted" style="margin:0;font-family:__FONT__;font-size:13px;line-height:20px;color:#7a7a87;">
                      &#9203;&nbsp; {{expiry}}
                    </p>
                  </td>
                </tr>

                <!-- How it works -->
                <tr>
                  <td class="px" style="padding:32px 40px 0 40px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="bg-soft" style="background-color:#f7f7f9;background-image:linear-gradient(#f7f7f9,#f7f7f9);border-radius:14px;">
                      <tr>
                        <td style="padding:20px 20px 6px 20px;">
                          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                            <tr>
                              <td class="step" width="33%" valign="top" style="padding:0 10px 14px 0;font-family:__FONT__;">
                                <div style="font-size:20px;line-height:24px;">&#128247;</div>
                                <div class="t-main" style="margin-top:6px;font-size:14px;font-weight:700;color:#0c0c10;">{{step1_title}}</div>
                                <div class="t-muted" style="margin-top:2px;font-size:13px;line-height:19px;color:#6b6b78;">{{step1_text}}</div>
                              </td>
                              <td class="step" width="33%" valign="top" style="padding:0 10px 14px 0;font-family:__FONT__;">
                                <div style="font-size:20px;line-height:24px;">&#9889;</div>
                                <div class="t-main" style="margin-top:6px;font-size:14px;font-weight:700;color:#0c0c10;">{{step2_title}}</div>
                                <div class="t-muted" style="margin-top:2px;font-size:13px;line-height:19px;color:#6b6b78;">{{step2_text}}</div>
                              </td>
                              <td class="step" width="33%" valign="top" style="padding:0 0 14px 0;font-family:__FONT__;">
                                <div style="font-size:20px;line-height:24px;">&#127748;</div>
                                <div class="t-main" style="margin-top:6px;font-size:14px;font-weight:700;color:#0c0c10;">{{step3_title}}</div>
                                <div class="t-muted" style="margin-top:2px;font-size:13px;line-height:19px;color:#6b6b78;">{{step3_text}}</div>
                              </td>
                            </tr>
                          </table>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>

                <!-- Fallback link -->
                <tr>
                  <td class="px" style="padding:28px 40px 36px 40px;">
                    <p class="t-muted" style="margin:0;font-family:__FONT__;font-size:12px;line-height:18px;color:#8a8a96;">
                      {{fallback}}<br>
                      <a href="{{link}}" target="_blank" style="color:{{link_color}};text-decoration:underline;word-break:break-all;">{{link}}</a>
                    </p>
                  </td>
                </tr>

              </table>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td class="px" align="center" style="padding:24px 40px 0 40px;">
              <p class="t-muted" style="margin:0;font-family:__FONT__;font-size:12px;line-height:19px;color:#8a8a96;">
                {{ignore}}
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

INVITATION_TEMPLATE = _TEMPLATE.replace("__FONT__", FONT)

# The reset e-mail keeps the invitation's look and swaps the "how it works" card for a reminder of the login
# (people sign in with it, not with their address, and forget it as often as the password).
_HOW = "<!-- How it works -->"
_FALLBACK = "<!-- Fallback link -->"
_LOGIN_CARD = """<!-- Login reminder -->
                <tr>
                  <td class="px" style="padding:28px 40px 0 40px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="bg-soft" style="background-color:#f7f7f9;background-image:linear-gradient(#f7f7f9,#f7f7f9);border-radius:14px;">
                      <tr>
                        <td style="padding:16px 20px;font-family:__FONT__;">
                          <div class="t-muted" style="font-size:12px;line-height:18px;color:#7a7a87;">{{login_label}}</div>
                          <div class="t-main" style="margin-top:2px;font-size:16px;line-height:24px;font-weight:700;color:#0c0c10;word-break:break-all;">{{login}}</div>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>

                """
_start, _end = _TEMPLATE.index(_HOW), _TEMPLATE.index(_FALLBACK)
RESET_TEMPLATE = (_TEMPLATE[:_start] + _LOGIN_CARD + _TEMPLATE[_end:]).replace("__FONT__", FONT)
