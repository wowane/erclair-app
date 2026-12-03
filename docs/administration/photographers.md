# Photographers

In **Administration → Photographers**, the admin [invites](#invitations) a person or creates the account and hands over the generated passwords (see [First photo](../getting-started/first-photo.md#2-create-a-photographer)). The login is also the FTP username and cannot be changed.

## Invitations

An invitation is a link containing a random token, stored only as a hash. It is valid for 7 days ([1 to 90](general.md)), works once, and every invalid link gets the same `404`. Resending it replaces the link. Opening it lets the person create their account, and signs them in.

Without [e-mail](email.md), the admin copies the link and sends it by hand.

## Manage an account

A photographer's page shows their activity, shared albums and latest imports. It offers these actions:

| Action | Effect |
|---|---|
| Reset the web password | Generates a new one and closes every session. FTP access is not affected |
| Reset two-factor authentication | Removes every method and recovery code, and closes every session |
| Suspend | Closes sessions, disables the FTP account, and shared albums stop answering. Photos are kept |
| Reactivate | The same credentials work again |
| Delete | Removes the account, its FTP account, its files and its photos. Cannot be undone |
| Open their space | Shows their photos, for support. A new FTP password is generated from there |
