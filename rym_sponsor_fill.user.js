// ==UserScript==
// @name         RYM sponsored list helper
// @version      1.2
// @description  Scrolls to the bottom, opens "Add to list" and fills the description for pages opened by the sponsorship tool
// @match        https://rateyourmusic.com/*
// @grant        none
// ==/UserScript==

(function () {
    "use strict";

    // Set this to your own list: the number after "list_id=" in its "add to list" link.
    const LIST_ID = "YOUR_LIST_ID";
    const STORE = "sponsorText";
    const PREFIX = "#sponsor=";
    const DATE_DELAY_MS = 1000; // Raise this if the date disappears too fast.

    if (location.hash.startsWith(PREFIX)) {
        if (!/^\d+$/.test(LIST_ID)) {
            alert("RYM sponsored list helper: set LIST_ID in the script first.");
            return;
        }
        // Page opened by the tool: remember the text, then open the list form.
        const text = decodeURIComponent(location.hash.slice(PREFIX.length));
        history.replaceState(null, "", location.pathname + location.search);
        sessionStorage.removeItem(STORE);

        const link = [...document.querySelectorAll('a[href*="/lists/new_item_a"]')]
            .find(a => new URL(a.href).searchParams.get("list_id") === LIST_ID);
        if (link) {
            sessionStorage.setItem(STORE, text);
        }
        window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" });
        if (link) {
            // Give the browser a moment to show the date before moving on.
            setTimeout(() => location.assign(link.href), DATE_DELAY_MS);
        }
        return;
    }

    const text = sessionStorage.getItem(STORE);
    const box = document.getElementById("item_description");
    const list = document.getElementById("list_id");
    if (text && box && list && list.value === LIST_ID) {
        if (!box.value) box.value = text;
        sessionStorage.removeItem(STORE);
        // Save Changes is left for you to click.
    }
})();
