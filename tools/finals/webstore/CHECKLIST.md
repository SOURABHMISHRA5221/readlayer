# Chrome Web Store submission checklist: Gloss 0.8.2

Sourabh registers and submits. Nothing here has been uploaded, paid for or submitted by an agent.
Listing text is in `listing.md`; images are in `assets/`.

## Read this first: the store gives the extension a new id

The build judges load unpacked has the fixed id `lnfamfbeffepopbmedfenfmgljoacbmg` (the `key` in
`apps/extension/manifest.base.json`). The Web Store refuses a package with a `key` and assigns
its own id on first upload. Until that new id is trusted, **the store-installed extension
installs but cannot connect or fetch notes**. Three places trust the id today:

| Where | What it does | Is it production? |
|---|---|---|
| `CORS_ORIGINS` in `apps/api/deploy.env.yaml` (and `tools/finals/deploy.finals.env.yaml`) | The API only answers `chrome-extension://lnfam…` | Yes: needs a production API deploy |
| `EXTENSION_ID` in `apps/web/src/lib/extension.ts` | The Connect page sends the session to that id only | Yes: needs a production web deploy |
| `apps/extension/.env.production` | The store build calls the production API | It is the production API |

Finals mode forbids production changes until the organisers confirm they are allowed. So the
order is: submit now (review takes days and needs none of this), and make the id trusted when
production may change. If a reviewer follows the test instructions before then, Connect will say
the extension isn't installed; the listing is still reviewable because the popup, the refusal
rules and the permissions don't need a session.

After the first upload, also copy the item's public key (Dashboard > Package > "View public key")
into `manifest.base.json` as `key`, so unpacked dev builds and the store item share one id from
then on. That is a code change for after the freeze, not for this stream.

## 1. Before you start

- [x] Package built: `tools/finals/webstore/build_zip.sh` writes
      `tools/finals/webstore/gloss-webstore-0.8.2.zip` (not committed; rebuild it, about 57 KB).
- [x] Package manifest checked by the script: Manifest V3, version 0.8.2, no `key`, permissions
      `activeTab`, `scripting`, `storage` only, no host permissions, no content scripts, no
      `<all_urls>`, 128px icon present.
- [x] Package contents: `manifest.json`, `background.js`, `content.js`, `popup.html`, `popup.js`,
      `popup.css`, one lazily loaded chunk (`youtube-*.js`), `icons/margo-128.png`. No source
      maps, no env files, no remote code.
- [ ] Developer account registered at https://chrome.google.com/webstore/devconsole with the
      one-time registration fee paid. **(Sourabh)**
- [ ] Account contact email verified, and the trader declaration answered (Non-trader). **(Sourabh)**

## 2. Package tab

- [ ] "New item" > upload `gloss-webstore-0.8.2.zip`. **(Sourabh)**
- [ ] Write down the item id the dashboard shows (32 letters). It is needed for the table above.

## 3. Store listing tab (values in `listing.md`)

| Field | Value | Ready |
|---|---|---|
| Title | `Gloss` (from the manifest) | [x] |
| Summary | from the manifest, 111 characters | [x] |
| Description | `listing.md`, "Description" | [x] |
| Category | Education | [x] |
| Language | English | [x] |
| Store icon 128x128 | `assets/icon-128.png` | [x] |
| Screenshot 1 | `assets/screenshot-1-notes-on-the-page-1280x800.jpg` | [x] |
| Screenshot 2 | `assets/screenshot-2-runs-when-you-click-1280x800.jpg` | [x] |
| Screenshot 3 | `assets/screenshot-3-refuses-private-pages-1280x800.jpg` | [x] |
| Screenshot 4 | `assets/screenshot-4-what-it-can-see-1280x800.jpg` | [x] |
| Small promo tile 440x280 | `assets/promo-small-440x280.jpg` | [x] |
| Marquee promo tile | left empty (optional) | [x] |
| Promo video | left empty (optional) | [x] |
| Official URL | left empty (optional) | [x] |
| Homepage URL | `https://glossreader.web.app` | [x] |
| Support URL | `https://github.com/SOURABHMISHRA5221/readlayer/issues` | [x] |
| Mature content | No | [x] |

Where the images come from: all are real captures of the product already in the repo, laid out
by `make_assets.py` (no new browsing session, no model call). Screenshot 1 is the extension on a
live Wikipedia page; 2 is the real popup; 3 is the popup on a Gmail tab and a bank login page;
4 is the web app's Connect page. Screenshot 4 was captured in October and its headline has since
changed by one word ("you read" is now "you open"); re-capture it from production if you want it
exact, or drop it (the store needs only one screenshot).

## 4. Privacy practices tab (values in `listing.md`)

| Field | Value | Ready |
|---|---|---|
| Single purpose | `listing.md`, "Single purpose" | [x] |
| Justification: activeTab | written | [x] |
| Justification: scripting | written | [x] |
| Justification: storage | written | [x] |
| Justification: host permissions | none requested | [x] |
| Remote code | No | [x] |
| Data usage | five categories ticked, each with its reason | [x] |
| Three certifications | all ticked | [x] |
| Privacy policy URL | `https://glossreader.web.app/privacy` | [x] |

The brief described the extension as "activeTab only". The manifest asks for three permissions
(`activeTab`, `scripting`, `storage`) and the store requires a justification for each, so all
three are justified. What is true, and what the listing says, is that there are no host
permissions: the extension can touch a page only after a click on its button.

The privacy policy page is the existing Privacy page; its section "The Gloss extension" covers
everything the data-usage answers disclose.

## 5. Distribution tab

| Field | Value | Ready |
|---|---|---|
| Payments | Free | [x] |
| Visibility | Unlisted first, Public after one install from the store works | [x] |
| Regions | All regions | [x] |

## 6. Test instructions (the reviewer's box)

- [x] Text in `listing.md`, "Notes for the reviewer". No username or password is needed: the
      demo needs no account.

## 7. Submit

- [ ] "Submit for review". Leave "Publish automatically after review" **off**, so the item goes
      live only when the id in the table above is trusted. **(Sourabh)**
- [ ] When review passes and production may change: add
      `chrome-extension://<new id>` to `CORS_ORIGINS`, set `EXTENSION_ID` to the new id (or accept
      both ids during the switch), deploy, then publish. **(Sourabh, after the organisers' yes)**
