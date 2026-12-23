"""Help with a misbehaving device: "What can I do if my tablet gets very hot?", "Why does my router keep restarting?",
"My smartwatch won't charge. How do I fix it?".

The request is read into a device and a problem. Devices fall into classes (a phone or tablet, a computer, a router,
a TV or console, a printer, a wearable, a speaker or headphones); problems into kinds (overheating, slow, freezing,
won't turn on, battery, Wi-Fi, restarting, sound, storage, updates, charging, Bluetooth pairing). Each problem has a
few safe checks in the order most people should try them, with class-specific wording where the steps differ, and a
line on when to stop and get it repaired. Authored rules in our own words; no model.
"""
import re

DEVICES = [
    ('mobile', r"(?:smart ?phone|phone|iphone|android|mobile|tablet|ipad|e-?reader|kindle)"),
    ('computer', r"(?:laptop|computer|pc|mac(?:book)?|desktop|chromebook|notebook)"),
    ('router', r"(?:router|modem|wi-?fi box|hub|mesh (?:point|system)|wi-?fi extender|extender)"),
    ('screen', r"(?:smart ?tv|tv|television|games? console|console|xbox|playstation|ps5|ps4|switch|streaming stick|fire ?stick|roku)"),
    ('printer', r"(?:printer|scanner)"),
    ('wearable', r"(?:smart ?watch|watch|fitness tracker|fitbit)"),
    ('audio', r"(?:bluetooth speaker|speaker|headphones|earbuds|airpods|soundbar|smart speaker)"),
]
PROBLEMS = [
    ('hot', r"\b(?:gets? (?:very |really |too |so )?hot|over-?heat\w*|(?:is |runs? |feels? )(?:very |really |too |so )?hot|burning up|warm to the touch)\b"),
    ('restart', r"\b(?:keeps? (?:restarting|rebooting|turning off|switching off|shutting down)|restarts? (?:itself|on its own|randomly)|turns? (?:itself )?off)\b"),
    ('freeze', r"\b(?:keeps? freezing|freez\w*|hangs?|crash\w*|unresponsive|stuck on)\b"),
    ('dead', r"\b(?:won'?t|will not|doesn'?t|does not|can'?t|cannot) (?:turn on|switch on|start|boot|power on)|\bis dead\b|no power\b"),
    ('charge', r"\b(?:won'?t|will not|doesn'?t|does not|isn'?t|is not|stopped) charg\w*|\bnot charging\b"),
    ('battery', r"\b(?:battery (?:drains?|dies?|runs? (?:out|down)|doesn'?t last|is bad)|runs? out of (?:battery|charge)|drains? (?:the )?battery|"
                r"battery life)\b"),
    ('slow', r"\b(?:(?:is |runs? |getting |so |really |very )*slow\w*|lag\w*|takes? ages)\b"),
    ('wifi', r"\b(?:(?:won'?t|will not|doesn'?t|does not|can'?t|cannot) connect|keeps? (?:disconnecting|dropping)|drop(?:s|ping)? (?:the )?(?:wi-?fi|connection|signal)|"
             r"no (?:internet|wi-?fi|signal)|wi-?fi (?:is )?(?:slow|weak|patchy|not working)|internet (?:is )?(?:slow|down|not working))\b"),
    ('pair', r"\b(?:won'?t|will not|doesn'?t|does not|can'?t|cannot) (?:pair|connect to (?:my )?(?:phone|bluetooth|laptop))|pairing\b"),
    ('sound', r"\b(?:no sound|has no sound|(?:sound|audio|volume) (?:is )?(?:not working|stopped|too (?:low|quiet)|crackl\w*|distort\w*)|can'?t hear)\b"),
    ('storage', r"\b(?:storage (?:is )?(?:full|almost full)|says (?:the )?storage|out of (?:storage|space)|no (?:storage|space) left|memory (?:is )?full|disk (?:is )?full)\b"),
    ('update', r"\b(?:won'?t|will not|doesn'?t|does not|can'?t|cannot) (?:update|install (?:the )?update)|update (?:fails?|failed|stuck|error)\b"),
    ('print', r"\b(?:won'?t|will not|doesn'?t|does not) print|paper jam|prints? (?:blank|streaky|faded)|offline\b"),
]
ASK = re.compile(r"(?i)^\s*(?:(?:ok|okay|so|hey|hi|help)[,!:\s]+)*(?:what (?:can|should|do) (?:i|we) do (?:if|when|about)|why (?:does|is|do|did|won'?t|will)|"
                 r"how (?:do|can|should) (?:i|we) (?:fix|stop|sort|deal with)|(?:my|our|the) |any (?:tips|ideas|advice)|help(?: me)?(?: with| fix)?|is it (?:normal|bad|ok))")

STEPS = {
    'hot': {
        '*': ["Turn it off or close what's running and let it cool somewhere shaded; don't put it in a fridge.",
              "Keep the vents clear: use it on a hard, flat surface, not a bed, sofa or cushion, and away from sun and radiators.",
              "Update the software, and check for an app or program working hard in the background."],
        'mobile': ["Let it cool out of its case and out of the sun; stop charging and gaming until it does.",
                   "Close apps you aren't using and update the system and apps; a stuck app often runs the processor hard.",
                   "Charge with the original or a good-quality charger, on a hard surface rather than under a pillow."],
        'computer': ["Check Task Manager (Windows) or Activity Monitor (Mac) for a program using lots of CPU and close it.",
                     "Use it on a hard, flat surface so the vents can breathe; a laptop stand helps.",
                     "Blow dust out of the vents with short bursts of compressed air while it's switched off."],
        'router': ["Give it space: out of cupboards, off the floor, away from other electronics, with nothing stacked on it.",
                   "Restart it, and check the maker's site or app for a firmware update.",
                   "Dust the vents; a router that's still very hot or smells of burning should be replaced by your provider."],
        'audio': ["Turn it off, unplug it and let it cool out of the sun.",
                  "Charge it with a suitable charger on a hard surface, and don't play it at full volume for hours.",
                  "If it's hot while switched off, or the case is swelling, stop using it: the battery may be failing."],
        'stop': "If it's too hot to hold, smells of burning, or the case bulges, unplug it, stop using it and get it checked.",
    },
    'slow': {
        '*': ["Restart it; that clears most short-term slowdowns.",
              "Install the system and app updates, then remove apps or programs you no longer use.",
              "Free some storage: keep at least 10 to 15 percent of the space empty."],
        'computer': ["Restart it, then check which programs open at start-up and switch off the ones you don't need.",
                     "Look in Task Manager or Activity Monitor for anything using lots of CPU or memory.",
                     "Free disk space, run the built-in security scan, and consider more memory or an SSD on an older machine."],
        'router': ["Restart the router (off for 30 seconds), and move it to a central, raised, open spot.",
                   "Run a speed test with a cable plugged in: if that's slow too, the problem is the line, so call your provider.",
                   "Check how many devices are connected and pause big downloads or streams on the others."],
        'stop': "If it's still very slow after a restart, updates and free space, back it up and ask about a factory reset or a repair.",
    },
    'freeze': {
        '*': ["Force a restart (hold the power button, or power and volume on many phones) and let it start fresh.",
              "Update the system and the apps, and note which app it freezes in; update or reinstall that one.",
              "Free some storage, and if it keeps happening, back up and try a reset."],
        'stop': "If it freezes even after a reset, it may be failing hardware: back up what you can and get it looked at.",
    },
    'dead': {
        '*': ["Charge it for at least 30 minutes with a different cable, charger and socket, then try again.",
              "Do a force restart: hold the power button for 10 to 20 seconds (on many phones, power and volume down together).",
              "Check for signs of life: a charging light, a vibration or a sound means the screen might be the problem, not the power."],
        'computer': ["Try another socket and charger, and check the charging light on the laptop.",
                     "Remove any USB devices, then hold the power button for 15 to 30 seconds and try again.",
                     "Listen for fans or look for keyboard lights: if those come on, the screen or display connection may be the fault."],
        'screen': ["Check it's plugged in at the wall, try another socket, and look for a standby light.",
                   "Unplug it for a full minute, then plug it back and press the power button on the device itself, not the remote.",
                   "Replace the remote's batteries; many 'dead' TVs are a flat remote."],
        'stop': "If it still shows no sign of life, or it got wet or was dropped, take it for a repair rather than opening it.",
    },
    'charge': {
        '*': ["Try a different cable, charger and wall socket; cables fail more often than devices.",
              "Look inside the charging port with a torch and gently clear lint with a wooden toothpick, with the device off.",
              "Restart it while plugged in, and leave it charging for half an hour before deciding it's dead."],
        'stop': "If it won't charge with a known-good cable and a clean port, the port or battery needs a repair.",
    },
    'battery': {
        '*': ["Check the battery settings to see which app or feature uses the most, and limit or remove it.",
              "Turn the screen brightness down, shorten the screen-off time, and switch off location, Bluetooth and Wi-Fi when you don't need them.",
              "Install updates, and look at battery health: a worn battery (often below about 80 percent) is worth replacing."],
        'computer': ["Use the battery-saver mode, lower the screen brightness, and close programs you aren't using.",
                     "Check which apps use the most power in the battery settings, and unplug accessories that draw power.",
                     "Check the battery health report; an old battery holds less charge and can be replaced."],
        'stop': "If the battery swells, gets hot, or drops from high to empty suddenly, stop charging it and get it replaced.",
    },
    'wifi': {
        '*': ["Turn Wi-Fi off and on, then restart both the device and the router.",
              "Forget the network and rejoin it, typing the password carefully.",
              "Move closer to the router, and check whether other devices connect; if none do, the router or line is the problem."],
        'router': ["Restart the router (off for 30 seconds), and check the lights against the maker's guide.",
                   "Plug a laptop in with a cable: if that works, the Wi-Fi is the problem; if not, the line is, so check your provider's status page.",
                   "Update the router's firmware, and move it somewhere central and open."],
        'stop': "If nothing connects and the router's lights show a fault, call your internet provider; it may be on their side.",
    },
    'pair': {
        '*': ["Turn Bluetooth off and on on both devices, and make sure the speaker or headphones are charged and in pairing mode.",
              "Forget or remove the device in your phone's Bluetooth list, then pair it again.",
              "Disconnect it from other phones or laptops nearby; many devices connect only to one at a time."],
        'stop': "If it still won't pair, reset it to factory settings (see the maker's guide) and pair it as new.",
    },
    'sound': {
        '*': ["Check the volume, mute and the sound output setting: it may be sending sound to headphones, a TV or a Bluetooth device.",
              "Unplug and replug cables, or disconnect Bluetooth, then restart the device.",
              "Try a different app or video to see if it's one app or everything, and install updates."],
        'screen': ["Check the TV's audio output setting (TV speakers, soundbar, HDMI ARC) and that it isn't muted on both the TV and the soundbar.",
                   "Switch off, unplug for a minute, and reseat the HDMI cables.",
                   "Try another input or app to see if it's one source or all of them."],
        'stop': "If there's no sound from anything after a restart and updates, the speaker may be faulty; ask for a repair.",
    },
    'storage': {
        '*': ["Check the storage settings to see what takes the most space; videos, photos and message attachments usually top the list.",
              "Back up photos and videos to a computer or cloud, then delete them from the device.",
              "Delete apps or games you don't use, and clear downloads and large message threads."],
        'computer': ["Empty the recycle bin or bin, and clear the Downloads folder.",
                     "Run the built-in disk clean-up, and uninstall programs you no longer use.",
                     "Move photos and videos to an external drive or cloud storage."],
        'stop': "If it says full but you can't find what's using the space, back up and ask the maker's support about a reset.",
    },
    'update': {
        '*': ["Charge it above 50 percent, connect to Wi-Fi, and restart it before trying again.",
              "Free some storage: updates often need several gigabytes of space.",
              "Check the date and time are set automatically, then try the update again."],
        'stop': "If it still fails, check the maker's support page; older devices sometimes stop getting updates.",
    },
    'restart': {
        '*': ["Install updates, and remove any app you added just before it started happening.",
              "Check it isn't overheating, and try a different charger in case the power is unstable.",
              "Back up, then try a factory reset if it keeps happening."],
        'router': ["Make sure it has space and isn't overheating, and plug it straight into the wall, not an extension.",
                   "Check for a firmware update in the maker's app or page.",
                   "Ask your provider to check the line: some routers restart when the connection drops."],
        'stop': "If it keeps restarting after a reset, the battery or power supply may be failing; get it checked.",
    },
    'print': {
        '*': ["Check it's on, has paper and ink, and isn't showing an error light; clear any jammed paper gently.",
              "Turn the printer and computer off and on, and set it as the default printer again.",
              "Make sure both are on the same Wi-Fi, or try a USB cable, and reinstall the printer from the maker's site."],
        'stop': "If it shows a hardware error after a restart, check the maker's support page for that error code.",
    },
}


def read(text):
    q = ' '.join((text or '').split())
    if not ASK.match(q) and not re.search(r"(?i)\bhow (?:do|can) i fix (?:it|this)\b|\bwhat (?:should|can|do) i do\b|"
                                         r"\b(?:any|some) (?:tips|ideas|advice)\b|\beasy fix\b|\bwhat should i check\b|"
                                         r"\b(?:best|easiest) way to (?:deal with|fix|sort out)\b|\bwhat causes\b|^help\b", q):
        return None
    dev = None
    for cls, rx in DEVICES:
        m = re.search(r"(?i)\b(?:my|our|the|a|this)\s+(?:new |old |kids'? |work )?(" + rx + r")\b", q)
        if m:
            dev = (cls, m.group(1))
            break
    if not dev:
        return None
    prob = next((p for p, rx in PROBLEMS if re.search(rx, q, re.I)), None)
    if not prob:
        return None
    if prob == 'print' and dev[0] != 'printer':
        return None
    if prob == 'pair' and dev[0] not in ('audio', 'wearable', 'mobile'):
        prob = 'wifi'
    return dev, prob


def _a(name):
    return ('An ' if name[:1].lower() in 'aeio' else 'A ') + name


def _an(name):
    return 'your ' + name                     # "your earbuds", "your iPhone": no article to get wrong


def reply(text):
    got = read(text)
    if not got:
        return None
    (cls, name), prob = got
    steps = STEPS[prob]
    points = steps.get(cls) or steps['*']
    why = re.match(r"(?i)\s*(?:\w+[,!:]\s+)*why\b", text or '')
    lead = {
        'hot': f"{_a(name)} gets hot when it's working hard, charging, or can't get rid of heat. Try these, in order:",
        'slow': f"A slow {name} usually needs a restart, updates or more free space. Try these, in order:",
        'freeze': f"When {_an(name)} freezes, it's usually a stuck app, old software or full storage. Try these, in order:",
        'dead': f"Most {name}s that won't turn on have a power problem rather than a broken {name}. Try these, in order:",
        'charge': f"{_a(name)} that won't charge usually has a cable, charger or dirty-port problem. Try these, in order:",
        'battery': f"Battery drain on {_an(name)} usually comes from the screen, background apps or an ageing battery. Try these:",
        'wifi': f"Connection problems on {_an(name)} are usually fixed by restarting and rejoining. Try these, in order:",
        'pair': f"Pairing problems with {_an(name)} usually clear when both sides start fresh. Try these, in order:",
        'sound': f"No sound from {_an(name)} is usually a setting or connection. Check these, in order:",
        'storage': f"Storage on {_an(name)} fills up mostly with videos, photos and app data. Try these:",
        'update': f"When {_an(name)} won't update, it's usually lack of charge, space or a stable connection. Try these, in order:",
        'restart': f"{_a(name)} that keeps restarting usually has a software, heat or power problem. Try these, in order:",
        'print': f"Most problems printing from {_an(name)} are paper, connection or driver issues. Try these, in order:",
    }[prob]
    if why and prob in ('hot', 'slow', 'restart', 'freeze', 'battery'):
        lead = lead.replace('Try these, in order:', 'What helps, in order:').replace('Try these:', 'What helps:')
    body = '\n'.join(f'{i}. {p}' for i, p in enumerate(points, 1))
    return dict(route='chat/device-help', sources=[],
                response=f"{lead}\n\n{body}\n\n{steps['stop']}",
                details='Device help: safe checks for the kind of problem and device named, in the order to try them '
                        '(device_help.py, authored rules; no model).')
