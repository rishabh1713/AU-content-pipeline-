# Connecting LinkedIn and Brevo

Both are optional, and this project doesn't use them by default. Without them, you post or send by hand from
the dashboard or the `ready/` files.
Put keys only in `.env` (copy `.env.example`). Never commit that file or paste a key into a chat.

## Brevo (newsletter)
1. Create an account at brevo.com and verify your sender email address.
2. Create a contact list with **only your own test addresses**. Its number is `BREVO_LIST_ID`.
3. Create an API key in the account settings, under SMTP & API. It is `BREVO_API_KEY`.
4. Set `BREVO_SENDER_EMAIL` to the verified address.

Sending is refused if the list has more than `BREVO_MAX_RECIPIENTS` contacts (10 unless changed).

## LinkedIn (your own profile)
1. Create an app at linkedin.com/developers. LinkedIn asks for a company Page to link it to.
2. On the app's Products tab, add **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**.
3. In the developer portal's OAuth token generator, choose the app and the scopes `openid`, `profile`
   and `w_member_social`. The result is `LINKEDIN_ACCESS_TOKEN`. It lasts about 60 days.

This free access can create a post but not a comment, so the first comment
with the source links is a file for you to paste yourself.

## Test, then go live
```
python scripts/publish.py --check
```
This sends nothing. When both show OK, set `PUBLISH_LIVE=yes`. From then on, approving a LinkedIn post
or newsletter really sends it at its scheduled time, including anything already approved and waiting.

## Scheduling
`python scripts/publish.py --loop` checks every 30 seconds while it runs. If the computer is off at the
scheduled time, the item goes out the next time it runs.

The LinkedIn connection sends text only. To post with the carousel, leave `LINKEDIN_ACCESS_TOKEN` empty and
post by hand from the `ready/linkedin` folder.
