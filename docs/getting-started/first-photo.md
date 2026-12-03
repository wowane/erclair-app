# First photo

With a [local stack](local-development.md) running, take a photo from the camera to the gallery.

The screenshots show the French interface; yours is in English unless you changed the language.

## 1. Sign in as admin

Open <http://localhost:3001> and sign in with the admin of `api/.env` (`admin` / `change-me-please` by default). You land in the administration space.

## 2. Create a photographer

Open **Photographers**. On a new instance, choose **Add a photographer**. Later, open the **Invitations** tab, use the round **+**, then **Create the account myself instead** (or go to `/admin/new`).

Enter a name and a login. The e-mail is optional.

!!! info "The login is also the FTP username"
    It has 3 to 32 characters (lowercase letters, digits, dot, dash, underscore; it starts with a letter or digit) and cannot be changed afterwards.

erclair then shows two generated passwords, **only once**:

- the **web password**, to sign in to the app;
- the **FTP password**, to type in the camera: 16 lowercase letters and digits, without look-alikes.

Copy both. A lost password cannot be displayed again, only replaced by a new one.

![The photographers list in the administration space](../screenshots/admin.png)

## 3. Send photos

Connect with an FTP client, such as [FileZilla](https://filezilla-project.org) or [Cyberduck](https://cyberduck.io), using these settings:

| Setting | Value |
|---|---|
| Protocol | FTP, without encryption |
| Host | `127.0.0.1` |
| Port | `2121` |
| Username | the photographer's login |
| Password | the **FTP password** |
| Transfer mode | passive |

Then drop a few JPEG or RAW files from your computer into the remote folder, at its root or in subfolders.

!!! note "Files disappear from the FTP client"
    This is expected: the worker removes each file from the FTP space once it has taken it.

??? tip "Without an FTP client"
    `make camera` simulates a camera: it sends six files (sample JPEGs and a fake RAW) over FTP. It needs `curl` and `python3`.

    ```bash
    make camera FTP_USER=<login> FTP_PASSWORD=<ftp password>
    ```

## 4. See them arrive

In a private window, sign in as the photographer with the login and the web password. **My space** shows the photos quickly, along with the camera's FTP settings and the import log.

![A photographer's space: latest photos and FTP connection card](../screenshots/space.png)

To check what happened to each file, open the **Journal** tab: every file is listed as stored, duplicate or rejected.

## Next

To send from a camera, see [Use a real camera](local-development.md#use-a-real-camera). The photographer's space includes a setup guide with the values to type.
