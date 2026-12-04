//! Helpers shared by the headless tests and the page dumper.
//!
//! The program under test is the compiled `ui/src/main.crush` (a `.cvm1`
//! blob: crush-gui does not resolve `import`, so run-tests.sh compiles it with
//! `crushc -L src` first). Its path comes from `BJ_UI_CVM1`.

use std::path::PathBuf;

use crush_gui::headless::HeadlessApp;
use crush_gui::run::{Grants, Source};

pub use arniko::reactive::keyboard_types::Key;

pub fn program() -> PathBuf {
    let path = std::env::var("BJ_UI_CVM1").expect("BJ_UI_CVM1 must name the compiled ui program");
    PathBuf::from(path)
}

/// Start the table with `--seed seed` and the given extra program arguments.
pub fn start(seed: i64, extra: &[&str]) -> HeadlessApp {
    let mut args = vec!["--seed".to_string(), seed.to_string()];
    args.extend(extra.iter().map(|a| a.to_string()));
    let grants = Grants {
        ui: true,
        args,
        ..Grants::default()
    };
    let app = HeadlessApp::start(Source::File(program()), grants);
    assert!(app.is_running(), "ui program ended early: {:?}", app.outcome());
    app
}

/// The opening tag of the element with this id, from the last rendered markup.
pub fn open_tag(app: &HeadlessApp, id: &str) -> String {
    let markup = app.markup().expect("a page was rendered");
    let needle = format!("id=\"{id}\"");
    let at = markup
        .find(&needle)
        .unwrap_or_else(|| panic!("no element with id {id} in the markup"));
    let start = markup[..at].rfind('<').unwrap();
    let end = at + markup[at..].find('>').unwrap();
    markup[start..=end].to_string()
}

pub fn disabled(app: &HeadlessApp, id: &str) -> bool {
    open_tag(app, id).contains(" disabled")
}

/// Ids of the move buttons that are enabled, in page order.
pub fn enabled_moves(app: &HeadlessApp) -> Vec<&'static str> {
    ["hit", "stand", "double", "deal"]
        .into_iter()
        .filter(|id| !disabled(app, id))
        .collect()
}

/// The card faces shown for one side ("player" or "dealer"), as `rank+suit`
/// text, e.g. `["10♠", "A♥"]`.
pub fn cards(app: &HeadlessApp, side: &str) -> Vec<String> {
    let mut out = Vec::new();
    for i in 0.. {
        match app.text_of(&format!("{side}-card-{i}")) {
            Some(face) => out.push(face),
            None => break,
        }
    }
    out
}

pub fn bankroll(app: &HeadlessApp) -> i64 {
    let text = app.text_of("bankroll").expect("bankroll badge");
    text.trim()
        .trim_start_matches("bankroll")
        .trim()
        .parse()
        .unwrap_or_else(|_| panic!("bankroll badge reads {text:?}"))
}
