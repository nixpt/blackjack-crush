//! Scripted clicks and keys through crush-gui's headless backend. The seeds
//! were picked by playing them with `examples/explore.rs`; the cards below are
//! what the library deals for that seed (6 decks, stand on soft 17).
use blackjack_ui_headless::*;

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

fn message(app: &crush_gui::headless::HeadlessApp) -> String {
    app.text_of("message").unwrap_or_default()
}

#[test]
fn fresh_table_offers_only_deal() {
    let app = start(42, &[]);
    assert_eq!(enabled_moves(&app), ["deal"]);
    assert_eq!(bankroll(&app), 500);
    assert!(cards(&app, "player").is_empty());
    assert!(message(&app).contains("Place a bet"));
    assert!(open_tag(&app, "bet").contains("value=\"10\""));
}

#[test]
fn deal_hides_the_hole_card() {
    let mut app = start(42, &[]);
    app.click("deal").unwrap();
    assert_eq!(cards(&app, "dealer"), strs(&["9♦"]));
    assert!(app.markup().unwrap().contains("id=\"hole-card\""));
    assert_eq!(app.text_of("dealer-total").unwrap().trim(), "9 + ?");
    assert_eq!(cards(&app, "player"), strs(&["3♦", "4♦"]));
    assert_eq!(app.text_of("player-total").unwrap().trim(), "7");
    assert_eq!(enabled_moves(&app), ["hit", "stand", "double"]);
    assert_eq!(bankroll(&app), 500);
}

#[test]
fn hit_then_stand_by_click_loses_17_to_19() {
    let mut app = start(42, &[]);
    app.click("deal").unwrap();
    app.click("hit").unwrap();
    assert_eq!(cards(&app, "player"), strs(&["3♦", "4♦", "10♠"]));
    assert_eq!(app.text_of("player-total").unwrap().trim(), "17");
    // double is no longer offered after a hit
    assert_eq!(enabled_moves(&app), ["hit", "stand"]);
    assert!(app.markup().unwrap().contains("id=\"hole-card\""));
    app.click("stand").unwrap();
    assert_eq!(cards(&app, "dealer"), strs(&["9♦", "10♦"]));
    assert!(!app.markup().unwrap().contains("id=\"hole-card\""));
    assert_eq!(app.text_of("dealer-total").unwrap().trim(), "19");
    assert_eq!(enabled_moves(&app), ["deal"]);
    assert_eq!(bankroll(&app), 490);
}

#[test]
fn arrow_down_stands_and_wins_against_a_dealer_bust() {
    let mut app = start(5, &[]);
    app.click("deal").unwrap();
    assert_eq!(cards(&app, "player"), strs(&["8♦", "10♣"]));
    app.press_key(Key::ArrowDown).unwrap();
    assert_eq!(cards(&app, "dealer"), strs(&["6♥", "9♦", "8♣"]));
    assert_eq!(app.text_of("dealer-total").unwrap().trim(), "bust 23");
    assert!(message(&app).contains("Player wins"));
    assert_eq!(bankroll(&app), 510);
    assert_eq!(enabled_moves(&app), ["deal"]);
}

#[test]
fn arrow_up_hits_into_a_bust() {
    let mut app = start(7, &[]);
    app.click("deal").unwrap();
    assert_eq!(cards(&app, "player"), strs(&["J♠", "3♣"]));
    app.press_key(Key::ArrowUp).unwrap();
    assert_eq!(cards(&app, "player"), strs(&["J♠", "3♣", "9♠"]));
    assert_eq!(app.text_of("player-total").unwrap().trim(), "bust 22");
    assert_eq!(cards(&app, "dealer"), strs(&["2♣", "6♦"]));
    assert_eq!(bankroll(&app), 490);
    assert_eq!(enabled_moves(&app), ["deal"]);
}

#[test]
fn arrow_right_doubles_the_bet() {
    let mut app = start(5, &[]);
    app.click("deal").unwrap();
    app.press_key(Key::ArrowRight).unwrap();
    assert_eq!(cards(&app, "player"), strs(&["8♦", "10♣", "8♣"]));
    assert_eq!(app.text_of("player-total").unwrap().trim(), "bust 26");
    assert_eq!(bankroll(&app), 480);
}

#[test]
fn illegal_moves_warn_and_change_nothing() {
    let mut app = start(42, &[]);
    app.click("hit").unwrap();
    assert!(message(&app).contains("Deal a hand first"));
    assert!(cards(&app, "player").is_empty());
    app.click("deal").unwrap();
    app.click("hit").unwrap();
    let before = cards(&app, "player");
    app.click("double").unwrap();
    assert_eq!(cards(&app, "player"), before);
    assert!(message(&app).contains('⚠'));
    assert_eq!(bankroll(&app), 500);
    // a second Deal while the hand is live is refused too
    app.click("deal").unwrap();
    assert!(message(&app).contains("Finish the hand first"));
    assert_eq!(cards(&app, "player"), before);
}

#[test]
fn bet_box_sets_the_stake_and_enter_deals() {
    let mut app = start(42, &[]);
    app.type_into("bet", "25").unwrap();
    app.press_enter("bet").unwrap();
    assert_eq!(cards(&app, "player"), strs(&["3♦", "4♦"]));
    assert_eq!(enabled_moves(&app), ["hit", "stand", "double"]);
    app.click("double").unwrap();
    // doubled 25 bet lost: 500 - 50
    assert_eq!(bankroll(&app), 450);
}

#[test]
fn a_bad_bet_is_refused() {
    let mut app = start(42, &[]);
    app.type_into("bet", "abc").unwrap();
    app.press_enter("bet").unwrap();
    assert!(message(&app).contains("whole bet"));
    assert!(cards(&app, "player").is_empty());
    assert_eq!(bankroll(&app), 500);
}

#[test]
fn a_blackjack_pays_three_to_two() {
    let mut app = start(11, &[]);
    app.click("deal").unwrap();
    assert_eq!(app.text_of("player-total").unwrap().trim(), "blackjack");
    assert_eq!(bankroll(&app), 515);
    assert_eq!(enabled_moves(&app), ["deal"]);
}

#[test]
fn several_hands_carry_the_bankroll() {
    let mut app = start(5, &[]);
    app.click("deal").unwrap();
    app.click("stand").unwrap();
    assert_eq!(bankroll(&app), 510);
    app.click("deal").unwrap();
    assert_eq!(enabled_moves(&app), ["hit", "stand", "double"]);
    app.click("stand").unwrap();
    assert_eq!(enabled_moves(&app), ["deal"]);
}

#[test]
fn escape_leaves_the_table() {
    let mut app = start(42, &[]);
    app.press_key(Key::Escape).unwrap();
    assert!(!app.is_running(), "program should have finished");
    assert!(message(&app).contains("You left the table with 500"));
}

#[test]
fn options_are_taken_from_the_arguments() {
    let app = start(42, &["--bankroll", "80", "--bet", "20"]);
    assert_eq!(bankroll(&app), 80);
    assert!(open_tag(&app, "bet").contains("value=\"20\""));
}
