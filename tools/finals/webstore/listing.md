# Gloss: Chrome Web Store listing text

Paste these into the Developer Dashboard. Field order follows the dashboard's tabs. Everything
here describes extension version 0.8.2 exactly as it ships; nothing is aspirational.

## Store listing tab

**Title** (from the manifest, not editable in the dashboard)

    Gloss

**Summary** (from the manifest `description`, 111 of 132 characters)

    Gloss notes the ideas in a news article you're likely to miss, explained your way. Runs only when you click it.

**Description**

    Gloss adds quiet notes to the article you're reading, only on the ideas you're likely to miss, explained in terms you already know. It never changes a word of the original.

    HOW IT WORKS
    Open a news article, click Gloss in the toolbar, and press "Read this page". A few terms get a thin underline. Open one and you get two short parts, always labelled:
    • Background: what the idea is, pitched to what you know, with an analogy from your own world (software, cricket, law and more).
    • What the author is saying: the article's own point, restated plainly, keeping its numbers, hedges and who said what.

    Every note is checked against the article before you see it. A note that doesn't hold up isn't shown.

    IT LEARNS WHAT YOU KNOW
    Tap "Knew this" and that idea stops being explained. Open a note and Gloss learns the idea was new. Over time you get fewer notes, on the things that are actually new to you.

    PRIVATE BY DESIGN
    • Nothing runs until you click. Gloss has no access to pages in the background and asks for no site permissions.
    • It reads only the article's text on the tab you clicked. Never forms, comments or anything you type.
    • Emails, phone numbers and card numbers are removed in your browser before anything is sent.
    • It refuses mail, banking and sign-in pages, and any page with a password or card field.
    • A page you bring in is visible only to you.
    • You can export or delete everything Gloss holds about you from the web app.

    GETTING STARTED
    Gloss works with a free Gloss account, or as a demo with no account. After installing, open glossreader.web.app/connect and press Connect. On a YouTube video, the popup offers "Open in Gloss" to read its transcript with notes.

    Gloss explains; it doesn't summarise or rewrite. Notes are AI-written explanations, clearly marked as not the author's words.

**Category**

    Education

**Language**

    English

**Store icon** (128x128)

    assets/icon-128.png

**Screenshots** (1280x800, JPEG, no alpha), in this order

    assets/screenshot-1-notes-on-the-page-1280x800.jpg
    assets/screenshot-2-runs-when-you-click-1280x800.jpg
    assets/screenshot-3-refuses-private-pages-1280x800.jpg
    assets/screenshot-4-what-it-can-see-1280x800.jpg

**Small promo tile** (440x280)

    assets/promo-small-440x280.jpg

**Marquee promo tile** (1400x560, optional)

    Leave empty.

**Promo video** (optional)

    Leave empty.

**Official URL** (optional; needs the site verified in Search Console)

    Leave empty.

**Homepage URL**

    https://glossreader.web.app

**Support URL**

    https://github.com/SOURABHMISHRA5221/readlayer/issues

**Mature content**

    No

## Privacy practices tab

**Single purpose**

    Gloss explains the ideas in the article on the current tab that this reader is likely to miss, as notes anchored to the article's own words. It does one thing: add those notes to the page the user clicked it on.

**Permission justification: activeTab**

    Gloss runs only when the user clicks its toolbar button and presses "Read this page". activeTab gives it temporary access to that one tab so it can read the article's text and draw the notes there. It has no access to any other tab, or to this tab before the click.

**Permission justification: scripting**

    After that click, Gloss uses chrome.scripting to inject its own bundled content script and stylesheet into the active tab. The script finds the article text and draws the note underlines and cards. All code is in the package; nothing is fetched and executed.

**Permission justification: storage**

    chrome.storage.session keeps the user's Gloss sign-in session (handed over by the Gloss web app when the user presses Connect) and two display choices, until the browser closes. Nothing is written to local or sync storage.

**Permission justification: host permissions**

    None requested. The manifest has no host_permissions, no optional permissions and no content_scripts.

**Are you using remote code?**

    No, I am not using remote code.
    Justification if asked: all JavaScript is bundled in the package. The extension calls the Gloss API for data (JSON) only.

**Data usage: what user data do you collect?** Tick these five, leave the rest unticked.

    [x] Personally identifiable information
        Why: a Gloss account id links the notes to the user's own knowledge profile. No name or email is stored by Gloss.
    [x] Authentication information
        Why: the Gloss sign-in session token is held in session storage and sent to the Gloss API with each request.
    [x] Web history
        Why: only the address of a page the user explicitly asked Gloss to read is sent and kept in their Gloss library. Pages they don't click Gloss on are never seen.
    [x] Website content
        Why: the title and article text of the page the user clicked Gloss on, with emails, phone numbers and card numbers removed in the browser first.
    [x] User activity
        Why: which Gloss notes the user opened or marked ("Knew this", "Helpful"), and time spent on paragraphs as word counts. Only interactions with Gloss's own notes; no keystrokes, no mouse tracking, nothing on pages where Gloss wasn't started.
    [ ] Health information
    [ ] Financial and payment information
    [ ] Personal communications
    [ ] Location

    (When unsure the dashboard asks you to over-disclose, and each of the five is true in a
    narrow sense. These match the Privacy page, section "The Gloss extension".)

**Certifications** (tick all three; each is true)

    [x] I do not sell or transfer user data to third parties, outside of the approved use cases.
    [x] I do not use or transfer user data for purposes that are unrelated to my item's single purpose.
    [x] I do not use or transfer user data to determine creditworthiness or for lending purposes.

    Note for the first one: article text is processed by Google Cloud (Gemini on Vertex AI) to
    write the notes, as a service provider, with no user identifier attached. That is an approved
    use (providing the item's single purpose), not a sale or transfer.

**Privacy policy URL**

    https://glossreader.web.app/privacy

## Distribution tab

**Payments**

    Free of charge. No in-app purchases.

**Visibility**

    Unlisted for the first submission (anyone with the link can install; it doesn't appear in search).
    Switch to Public after it has been tried from the store once. Review is the same for both.

**Distribution regions**

    All regions.

## Account tab (once, not per item)

**Publisher display name**

    Gloss

**Contact email**

    The developer account's email (the dashboard fills it in; verify it when asked).

**Trader declaration** (EU Digital Services Act)

    Non-trader: this is an individual's hackathon project and it is free.

## Notes for the reviewer (the "Notes" box under Test instructions)

    Gloss needs a signed-in session to show notes. To test without an account:
    1. Open https://glossreader.web.app and choose "Try it as a demo consumer".
    2. Open https://glossreader.web.app/connect and press Connect.
    3. Open any news article, click the Gloss toolbar button, press "Read this page".
    The extension requests no host permissions; it acts only on the tab where it was clicked.
