// Google Docs, Drive, Gmail, Calendar and Contacts live in the Google *account*, not the browser
// profile, so no browser tool can copy them directly. Google's own tools can; MoveON opens each
// one in the right profile. `where`: "old" = the profile you're leaving, "new" = the one you're moving into.

export const GOOGLE_STEPS = [
  {
    key: "drive", icon: "doc", title: "Docs, Sheets, Slides & Drive",
    sub: "Google's Transfer tool copies every file into your new account.",
    actions: [
      { label: "Start transfer", url: "https://takeout.google.com/transfer", where: "old", primary: true },
      { label: "Or download all", url: "https://takeout.google.com/", where: "old" },
    ],
  },
  {
    key: "gmail", icon: "mail", title: "Gmail",
    sub: "The same Transfer tool copies your email, labels included.",
    actions: [{ label: "Start transfer", url: "https://takeout.google.com/transfer", where: "old", primary: true }],
  },
  {
    key: "calendar", icon: "calendar", title: "Calendar",
    sub: "Export your calendars to a file, then import it in the new account.",
    actions: [
      { label: "1 · Export", url: "https://calendar.google.com/calendar/u/0/r/settings/export", where: "old", primary: true },
      { label: "2 · Import", url: "https://calendar.google.com/calendar/u/0/r/settings/export", where: "new" },
    ],
  },
  {
    key: "contacts", icon: "people", title: "Contacts",
    sub: "Export them, then import the file into the new account.",
    actions: [
      { label: "1 · Export", url: "https://contacts.google.com/", where: "old", primary: true },
      { label: "2 · Import", url: "https://contacts.google.com/", where: "new" },
    ],
  },
];

export const GOOGLE_NOTE =
  "School and work accounts: if your organization turned the Transfer tool off, use “Or download all” " +
  "or share the files you need with your new account.";
