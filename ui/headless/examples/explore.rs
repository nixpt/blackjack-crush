//! Play scripted moves and print what the page says; `BJ_DUMP_DIR` also saves
//! the markup of every step as `step-N.html`. Usage:
//!   explore SEED click:deal click:hit key:ArrowDown ...
use blackjack_ui_headless::*;

fn main() {
    let mut argv = std::env::args().skip(1);
    let seed: i64 = argv.next().expect("seed").parse().unwrap();
    let mut app = start(seed, &[]);
    let dump = std::env::var("BJ_DUMP_DIR").ok();
    let mut n = 0;
    let show =|app: &crush_gui::headless::HeadlessApp, label: &str, n: &mut i32| {
        println!(
            "[{label}] dealer={:?} {:?} player={:?} {:?} bankroll={} moves={:?}",
            cards(app, "dealer"),
            app.text_of("dealer-total"),
            cards(app, "player"),
            app.text_of("player-total"),
            app.text_of("bankroll").unwrap_or_default(),
            enabled_moves(app)
        );
        println!("    message: {:?}", app.text_of("message"));
        if let Some(dir) = &dump {
            std::fs::write(format!("{dir}/step-{n}.html"), app.markup().unwrap()).unwrap();
        }
        *n += 1;
    };
    if let Some(dir) = &dump {
        // the stylesheet crush-gui's desktop window injects, for screenshots
        std::fs::write(format!("{dir}/arniko.css"), arniko::ARNIKO_STYLES).unwrap();
    }
    show(&app, "start", &mut n);
    for step in argv {
        let (kind, arg) = step.split_once(':').unwrap();
        match kind {
            "click" => app.click(arg).unwrap(),
            "type" => {
                let (id, text) = arg.split_once('=').unwrap();
                app.type_into(id, text).unwrap()
            }
            "enter" => app.press_enter(arg).unwrap(),
            "key" => {
                let key = match arg {
                    "Escape" => Key::Escape,
                    "ArrowUp" => Key::ArrowUp,
                    "ArrowDown" => Key::ArrowDown,
                    "ArrowRight" => Key::ArrowRight,
                    other => panic!("key {other}"),
                };
                app.press_key(key).unwrap()
            }
            other => panic!("step kind {other}"),
        }
        show(&app, &step, &mut n);
    }
}
