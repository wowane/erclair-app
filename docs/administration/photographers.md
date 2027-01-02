# Photographers

In **Administration → Photographers**, the admin [invites](#invitations) a person or creates the account and hands over the generated passwords (see [First photo](../getting-started/first-photo.md#2-create-a-photographer)). The login is also the FTP username and cannot be changed.

## Invitations

An invitation is a link containing a random token, stored only as a hash. It is valid for 7 days ([1 to 90](general.md)), works once, and every invalid link gets the same `404`. Resending it replaces the link. Opening it lets the person create their account, and signs them in.

Without [e-mail](email.md), the admin copies the link and sends it by hand.

## Open sign-up

Off by default. Once it is on, the sign-in page offers **Create one**: anyone with an e-mail address can create their own photographer account. It needs [e-mail](email.md), and stays closed without it.

```bash title="api.env"
API_SIGNUP_ENABLED=true
API_SIGNUP_DAILY_EMAILS=50
API_SIGNUP_MAX_ACCOUNTS=100
API_MAIL_DAILY_LIMIT=200
API_TRUSTED_PROXIES=172.30.80.0/24
```

Use your own addresses for `API_TRUSTED_PROXIES`: see [Client address](audit.md#client-address). The others can also be set in **Administration → General**, which shows how much of each limit is used.

1. The person types their address. Nothing is created yet.
2. They receive a link containing a random token, stored only as a hash. It is valid for 24 hours and works once.
3. The link lets them choose their name, login and password, creates the account and signs them in.

The answer is the same whether or not the address has an account; an address that has one receives nothing. An address that is never confirmed is deleted within about an hour of its link expiring. Names such as `admin` or `support` cannot be taken as a login.

Each request sends an e-mail, so requests are limited:

| Limit | Value | Beyond it |
|---|---|---|
| Per mailbox (`name+tag@` counts as `name@`) | 1 every 10 minutes, 3 over 24 hours | No e-mail, same answer |
| Per visitor (an IPv4 address or an IPv6 /64) | 5 per hour, 10 over 24 hours | Refused |
| Whole instance, [address changes](#address-changes) included | `API_SIGNUP_DAILY_EMAILS` over 24 hours | Refused until earlier e-mails are 24 hours old |
| Photographers, invited ones and suspended ones included | `API_SIGNUP_MAX_ACCOUNTS` | Sign-up closes |

- **Without `API_TRUSTED_PROXIES` there is no limit per visitor**: the API sees every visitor at the web app's address.
- Someone determined can use up the day's e-mails and keep others from signing up until the next day. The accounts they create can still ask for password resets and sign-in codes, to their own confirmed address: `API_MAIL_DAILY_LIMIT` bounds everything together.
- There is no storage quota per account: a photographer can send as many photos as your storage takes. Watch it on an instance open to everyone.
- Turning sign-up off also closes the links already sent.

## Address changes

Photographers change their own e-mail address in **My account**. When [e-mail](email.md) is set up, the new address receives a link, valid for 24 hours, and replaces the current one once it is confirmed: nobody can use somebody else's mailbox. Saving the current address again cancels the change: the link stops working. The answer does not tell whether the address already has an account.

- At most 5 requests per account over 24 hours, and the limits per mailbox of open sign-up. They count in `API_SIGNUP_DAILY_EMAILS`, even when sign-up is off.
- Changing or resetting the password cancels the request.
- Without e-mail, the address changes at once. So does removing it.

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
