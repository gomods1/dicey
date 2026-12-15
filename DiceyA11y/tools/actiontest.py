"""Dev: Enter on every item of the battle's actions row, checked against the game's state.

    python tools/actiontest.py            in the fight that is running (companion started with --dev)
    for who in Warrior Thief Robot Inventor Witch Jester; do
        sh tools/relaunch.sh "character=$who enemy=Frog"; sleep 4; python tools/actiontest.py; done

For each action: goes to it by the arrows until the mod names it, presses Enter, and says what
changed in the game (the prompt that opened, the turn that ended, a skill's effect). Then ends a
turn again the way a player in a hurry does: to the actions while the dice are still rolling, Enter
once they have landed (the row used to jump back to the dice there, 2026-12-15).
"""
import io
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bridge import Bridge, UNIT  # noqa: E402

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "companion", "bin", "Release",
                   "net9.0-windows", "win-x64", "diceya11y.log")
C = "{states.Combat}"
bridge = Bridge()
dev = open(r"\\.\pipe\DiceyA11yDev", "r+b", buffering=0)
log = open(LOG, encoding="utf-8", errors="replace")
log.seek(0, 2)
bad = 0


def batch(*exprs):
    return bridge.request("batch", UNIT.join(exprs)).split(UNIT)


def key(name, settle=0.45):
    dev.write(f"key {name}\n".encode())
    reply = b""
    while not reply.endswith(b"\n"):
        reply += dev.read(4096)
    time.sleep(settle)
    return heard()


def heard():
    return [line.split("Spoke: ", 1)[1].rstrip() for line in log if "Spoke: " in line]


def state():
    s, limit, flee, dice = batch(C + ".state", "{displayobjects.LimitBreakPrompt}.showing", C + ".flee_showprompt",
                                 "{Game}.player.dicepool.length")
    return {"state": s[2:], "limit": limit == "b:1", "flee": flee == "b:1", "dice": dice}


def wait_for(test, seconds):
    end = time.time() + seconds
    while time.time() < end:
        s = state()
        if test(s):
            return s
        time.sleep(0.02)
    return None


def my_turn(seconds=40):
    """Waits for the dice to be down; a fighter's speech holds the opening until Enter (not in textboxmap: Madison's)."""
    end = time.time() + seconds
    last, since = "", time.time()
    while time.time() < end:
        now = state()["state"]
        if now.endswith("playerturn:allocatedice"):
            time.sleep(1.0)
            heard()
            return True
        if now != last:
            last, since = now, time.time()
        elif now == "playerturn:rolldice" and time.time() - since > 3:
            key("Confirm")
            since = time.time()
        time.sleep(0.1)
    return False


def to_actions():
    said = []
    for _ in range(6):
        said = key("Down", 0.3)
    for _ in range(6):
        said = key("Left", 0.2) or said
    return said[-1] if said else ""


def check(ok, what):
    global bad
    bad += 0 if ok else 1
    print(("ok    " if ok else "WRONG ") + what)


def items():
    """Every action as the mod names it, left to right."""
    names = [to_actions()]
    for _ in range(8):
        said = key("Right", 0.25)
        if not said or said[-1] == names[-1]:
            break
        names.append(said[-1])
    names[0] = names[0].split(": ", 1)[1] if names[0].startswith("Your actions: ") else names[0]
    return names


def main():
    bridge.request("set", "{Game}.monster\x1fhp\x1f200")
    if not my_turn():
        raise SystemExit("not the player's turn")
    names = items()
    for n in names:
        print("      -", n)
    for i, name in enumerate(names):
        if name.startswith(("End turn", "Flee")):
            continue
        to_actions()
        for _ in range(i):
            key("Right", 0.2)
        before = state()
        said = key("Confirm", 2.0)   # a reroll is read 1.3 s after the key
        after = state()
        if "limit break" in name:
            check(after["limit"], f"Enter on '{name[:40]}' opens the limit break: {said[-1:]}")
            key("Back", 0.6)
            check(not state()["limit"], "Escape closes it")
        else:
            check(bool(said) or before != after, f"Enter on '{name[:40]}': {said}")
            my_turn(8)
    names = items()
    may_flee = batch(C + ".canflee", "{Rules}.disableflee") == ["b:1", "b:0"]
    check(may_flee == any(n.startswith("Flee") for n in names), f"Flee is {'' if may_flee else 'not '}on the row, as the game has it")
    if may_flee:
        said = key("Confirm", 0.8)
        check(state()["flee"], f"Enter on Flee asks: {said[-1:]}")
        key("Back", 0.6)
        check(not state()["flee"], "Escape closes it")
        key("Left", 0.4)
    key("Confirm", 0)
    check(wait_for(lambda s: s["state"].startswith(("playerturn:endturn", "monsterturn")), 4) is not None, "Enter on End turn ends the turn")

    check(wait_for(lambda s: s["state"].startswith("playerturn:roll"), 60) is not None, "the next turn begins")
    for _ in range(4):
        key("Down", 0.05)
    for _ in range(6):
        key("Right", 0.02)
    if may_flee:
        key("Left", 0.05)
    early = state()["state"]
    my_turn()
    key("Confirm", 0)
    check(wait_for(lambda s: s["state"].startswith(("playerturn:endturn", "monsterturn")), 4) is not None,
          f"End turn reached during '{early}', Enter once the dice are down ends the turn")
    print("all right" if bad == 0 else f"{bad} WRONG")


main()
