/*
 * The fake Borderless dev page (templates/dev/signin.html): search and
 * filters, the ⋯ quick controls, the claims dialog, Reset fake, Forget this
 * browser and the toasts. Vanilla, no build, no inline handler. Every change
 * goes through the fake's own /__fake controls and the card is patched from
 * the answer. A card's "Sign in" and "Continue as" are plain forms: they
 * work without this file.
 */
(() => {
  'use strict';

  const menu = document.getElementById('menu');
  if (!menu) return; // the page a sign-in that can't start answers

  const claimsDialog = document.getElementById('claims');
  const resetDialog = document.getElementById('reset');
  const search = document.getElementById('q');
  const tabs = [...document.querySelectorAll('[data-tab]')];
  const noMatch = document.querySelector('[data-nomatch]');
  const toasts = document.getElementById('toasts');
  const toastTemplate = document.getElementById('toast-template');
  const phone = window.matchMedia('(width < 768px)');

  const BADGES = {
    PSP: 'badge-primary',
    BASE: 'badge-accent',
    STARTER: 'badge-info',
    FREE: 'badge-neutral',
  };
  const MEMBERSHIP_CLASSES = [...Object.values(BADGES), 'badge-soft', 'badge-dash'];

  // Each person: the card, the account now, the file's values (null when
  // dev-accounts.json does not hold the person) and the claims now.
  const people = new Map();
  for (const card of document.querySelectorAll('article.person')) {
    people.set(card.dataset.sub, {
      card,
      state: JSON.parse(card.dataset.state),
      file: JSON.parse(card.dataset.file),
      claims: JSON.parse(card.dataset.claims),
    });
  }

  let tab = 'all';
  let current = null; // the person the ⋯ menu shows
  let menuOpener = null;
  let dialogOpener = null;

  // ---- State ------------------------------------------------------------

  const isEdge = (state) =>
    !state.membership || !state.email_verified || state.deny;

  const inTab = (state, id) =>
    id === 'all' ? true : id === 'edge' ? isEdge(state) : state.membership === id;

  const changed = (person) =>
    person.file !== null &&
    (person.state.membership !== person.file.membership ||
      person.state.email_verified !== person.file.email_verified ||
      person.state.deny !== person.file.deny);

  // The account a control answered with: the card's state and the claims
  // the fake would now sign (borderless_membership only when there is one).
  function take(person, account) {
    const membership = account.membership ?? null;
    person.state = {
      membership,
      email_verified: account.email_verified !== false,
      deny: Boolean(account.deny),
    };
    person.claims.email_verified = person.state.email_verified;
    delete person.claims.borderless_membership;
    if (membership !== null) person.claims.borderless_membership = membership;
    person.card.dataset.state = JSON.stringify(person.state);
    person.card.dataset.claims = JSON.stringify(person.claims);
    paint(person);
  }

  function membershipBadge(badge, membership) {
    badge.classList.remove(...MEMBERSHIP_CLASSES);
    badge.classList.add(
      membership ? BADGES[membership] || 'badge-soft' : 'badge-dash',
    );
    badge.textContent = membership || 'No membership';
  }

  function paint(person) {
    const { card, state } = person;
    const slot = (name) => card.querySelector(`[data-badge="${name}"]`);
    membershipBadge(slot('membership'), state.membership);
    slot('unverified').hidden = state.email_verified;
    slot('verified').hidden = !state.email_verified;
    slot('deny').hidden = !state.deny;
    slot('changed').hidden = !changed(person);
  }

  // ---- Search and filters ----------------------------------------------

  function filter() {
    const query = search.value.trim().toLowerCase();
    // The card whose menu is open stays in sight even when a change takes
    // the person out of the tab: the desktop menu sits inside it, and the
    // sheet gives focus back to its ⋯ button. settleMenu filters again once
    // the menu is closed.
    const kept = menu.open ? current : null;
    let shown = 0;
    for (const person of people.values()) {
      const show =
        person === kept ||
        (inTab(person.state, tab) &&
          (!query || person.card.dataset.search.includes(query)));
      person.card.hidden = !show;
      if (show) shown += 1;
    }
    for (const button of tabs) {
      const on = button.dataset.tab === tab;
      button.classList.toggle('tab-active', on);
      button.setAttribute('aria-pressed', String(on));
      let count = 0;
      for (const person of people.values()) {
        if (inTab(person.state, button.dataset.tab)) count += 1;
      }
      button.querySelector('[data-count]').textContent = String(count);
    }
    if (noMatch) noMatch.hidden = people.size === 0 || shown > 0;
    // Focus never stays on a card this filter hid.
    if (document.activeElement?.closest('article.person')?.hidden) {
      search.focus();
    }
  }

  // ---- Talking to the fake ---------------------------------------------

  async function post(path, body) {
    let response;
    try {
      response = await fetch(path, {
        method: 'POST',
        credentials: 'same-origin',
        headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new Error('Nothing changed: the fake did not answer.');
    }
    if (!response.ok) {
      throw new Error(`Nothing changed: the fake answered ${response.status}.`);
    }
    return response.json();
  }

  const accountPath = (person) =>
    `/__fake/accounts/${encodeURIComponent(person.card.dataset.sub)}`;

  function toast(text) {
    const box = toastTemplate.content.firstElementChild.cloneNode(true);
    box.querySelector('.toast-text').textContent = text;
    toasts.replaceChildren(box);
  }

  // ---- Filling a menu or a dialog with a person -------------------------

  function fill(root, person) {
    const { dataset } = person.card;
    for (const el of root.querySelectorAll('[data-fill="first"]')) {
      el.textContent = dataset.first;
    }
    const name = root.querySelector('[data-fill="name"]');
    if (name) name.textContent = dataset.name;
    const username = root.querySelector('[data-fill="username"]');
    if (username) username.textContent = `@${dataset.username}`;
    const avatar = root.querySelector('[data-fill="avatar"]');
    if (avatar) avatar.src = dataset.avatar;
  }

  // ---- The ⋯ menu --------------------------------------------------------

  function syncMenu() {
    if (!current) return;
    const { state } = current;
    const select = menu.querySelector('[data-control="membership"]');
    const value = state.membership ?? '';
    if (![...select.options].some((option) => option.value === value)) {
      select.add(new Option(value, value));
    }
    select.value = value;
    menu.querySelector('[data-control="email_verified"]').checked =
      state.email_verified;
    menu.querySelector('[data-control="deny"]').checked = state.deny;
    menu.querySelector('[data-action="undo"]').hidden = !changed(current);
    membershipBadge(menu.querySelector('[data-fill="membership"]'), state.membership);
  }

  // After the menu closes: the card it kept in sight leaves the page if a
  // change took the person out of the tab or the search, and focus goes
  // back to the ⋯ button, or to the search when the card is gone.
  function settleMenu(focus) {
    const button = menuOpener;
    menuOpener = null;
    current = null;
    filter();
    if (!button) return;
    button.setAttribute('aria-expanded', 'false');
    if (!focus) return;
    if (button.isConnected && !button.closest('article.person').hidden) {
      button.focus();
    } else {
      search.focus();
    }
  }

  function closeMenu(focus) {
    if (!menu.open) return;
    menu.close();
    settleMenu(focus);
  }

  function openMenu(person, button) {
    if (menu.open && current === person) {
      closeMenu(true);
      return;
    }
    closeMenu(false);
    current = person;
    menuOpener = button;
    fill(menu, person);
    syncMenu();
    button.setAttribute('aria-expanded', 'true');
    if (phone.matches) {
      // A bottom sheet (board PhoneControls).
      menu.className = 'quick modal modal-bottom';
      document.body.append(menu);
      menu.showModal();
    } else {
      // Under the card's ⋯ button (board DeskControls).
      menu.className = 'quick';
      person.card.append(menu);
      menu.show();
    }
    menu.querySelector('[data-control="membership"]').focus();
  }

  // Closed by the browser (Esc on the sheet, a tap on its backdrop).
  menu.addEventListener('close', () => {
    if (!menu.open && menuOpener) settleMenu(true);
  });

  menu.addEventListener('change', async (event) => {
    const control = event.target.closest('[data-control]');
    if (!control || !current) return;
    const person = current;
    const key = control.dataset.control;
    const value = key === 'membership' ? control.value || null : control.checked;
    try {
      take(person, await post(accountPath(person), { [key]: value }));
      filter();
    } catch (error) {
      toast(error.message);
    }
    if (current === person) syncMenu();
  });

  async function undo() {
    const person = current;
    try {
      take(person, await post(accountPath(person), person.file));
      filter();
    } catch (error) {
      toast(error.message);
    }
    if (current === person) {
      syncMenu();
      menu.querySelector('[data-control="membership"]').focus();
    }
  }

  async function endSessions() {
    const person = current;
    const first = person.card.dataset.first;
    try {
      await post(
        `/__fake/grants/${encodeURIComponent(person.card.dataset.sub)}/revoke`,
      );
      toast(
        `Ended ${first}’s sessions. Applika’s next refresh for ${first} fails, so ${first} signs in again.`,
      );
    } catch (error) {
      toast(error.message);
    }
    closeMenu(true);
  }

  // ---- The claims dialog and the reset confirmation ---------------------

  function openDialog(dialog, button) {
    closeMenu(false);
    dialogOpener = button;
    dialog.showModal();
  }

  for (const dialog of [claimsDialog, resetDialog]) {
    dialog.addEventListener('close', () => {
      if (dialogOpener && dialogOpener.isConnected) dialogOpener.focus();
      dialogOpener = null;
    });
  }

  function openClaims(person, button) {
    fill(claimsDialog, person);
    claimsDialog.querySelector('[data-fill="claims"]').textContent =
      JSON.stringify(person.claims, null, 2);
    claimsDialog
      .querySelector('[data-fill="signin"]')
      .setAttribute('form', person.card.dataset.form);
    openDialog(claimsDialog, button);
  }

  function openReset(button) {
    const count = [...people.values()].filter(changed).length;
    resetDialog.querySelector('[data-fill="reset-line"]').textContent = count
      ? `${count} ${count === 1 ? 'changed account goes' : 'changed accounts go'} back to dev-accounts.json.`
      : 'No account is changed right now.';
    openDialog(resetDialog, button);
  }

  async function confirmReset() {
    try {
      await post('/__fake/reset');
    } catch (error) {
      resetDialog.close();
      toast(error.message);
      return;
    }
    for (const [sub, person] of people) {
      if (person.file === null) {
        // Added through the controls: gone with the reset.
        person.card.remove();
        people.delete(sub);
      } else {
        take(person, person.file);
      }
    }
    document.querySelector('[data-session]')?.remove();
    filter();
    resetDialog.close();
    toast('The fake is reset. Anyone signed in to Applika through it signs in again.');
  }

  // ---- Forget this browser ---------------------------------------------

  async function forget() {
    try {
      await post('/__fake/forget-browser');
    } catch (error) {
      toast(error.message);
      return;
    }
    document.querySelector('[data-session]')?.remove();
    search.focus();
    toast('This browser is signed out of the fake. The next sign-in shows the cards.');
  }

  // ---- Wiring -------------------------------------------------------------

  search.addEventListener('input', filter);

  document.addEventListener('click', (event) => {
    const tabButton = event.target.closest('[data-tab]');
    if (tabButton) {
      // A click on a tab is a click outside the desktop menu too.
      if (menu.open && !menu.matches(':modal')) closeMenu(false);
      tab = tabButton.dataset.tab;
      filter();
      return;
    }
    const button = event.target.closest('[data-action]');
    const card = button?.closest('article.person');
    const person = card ? people.get(card.dataset.sub) : null;
    switch (button?.dataset.action) {
      case 'menu':
        openMenu(person, button);
        return;
      case 'claims':
        openClaims(person, button);
        return;
      case 'close':
        closeMenu(true);
        return;
      case 'end':
        endSessions();
        return;
      case 'undo':
        undo();
        return;
      case 'reset':
        openReset(button);
        return;
      case 'reset-confirm':
        confirmReset();
        return;
      case 'forget':
        forget();
        return;
      case 'show-everyone':
        search.value = '';
        tab = 'all';
        filter();
        search.focus();
        return;
      case 'dismiss':
        toasts.replaceChildren();
        return;
      default:
        break;
    }
    // A click anywhere else closes the desktop menu.
    if (menu.open && !menu.matches(':modal') && !menu.contains(event.target)) {
      closeMenu(false);
    }
  });

  // Esc closes the desktop menu (the sheet and the dialogs close by
  // themselves), and focus goes back to the button that opened it.
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && menu.open && !menu.matches(':modal')) {
      event.preventDefault();
      closeMenu(true);
    }
  });

  // From desktop to phone or back: the menu's place no longer fits.
  phone.addEventListener('change', () => closeMenu(false));
})();
