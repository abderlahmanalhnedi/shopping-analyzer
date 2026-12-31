// Firefox that is only used for the Lidl login
user_pref("browser.startup.homepage", "https://www.lidl.de/mla/");
// Reopen the last page, this also keeps cookies without an expiry date
user_pref("browser.startup.page", 3);
user_pref("browser.sessionstore.resume_from_crash", true);
user_pref("browser.sessionstore.max_resumed_crashes", -1);
user_pref("toolkit.startup.max_resumed_crashes", -1);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.preonboarding.enabled", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("signon.rememberSignons", false);
user_pref("intl.accept_languages", "de-DE, de, en");
user_pref("intl.locale.requested", "de");
