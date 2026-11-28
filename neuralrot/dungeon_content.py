"""Original rooms, objects and puzzle rules for the adventure tapes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Exit:
    room: str
    requires: str = ""
    blocked: str = ""
    concealed: bool = False


@dataclass(frozen=True)
class Room:
    title: str
    detail: str
    brief: str
    exits: dict[str, Exit | str]
    air: tuple[str, ...] = ()


@dataclass(frozen=True)
class Thing:
    room: str
    detail: str
    verbs: tuple[str, ...] = ()
    portable: bool = False
    reveal: str = ""


@dataclass(frozen=True)
class Rule:
    room: str
    commands: tuple[str, ...]
    text: str
    flag: str = ""
    requires: tuple[str, ...] = ()
    otherwise: str = "Nothing happens."
    points: int = 0
    give: str = ""
    receive: str = ""
    clue: tuple[str, ...] = ()
    ending: str = ""


@dataclass(frozen=True)
class Tape:
    title: str
    opening: str
    rooms: dict[str, Room]
    things: dict[str, Thing]
    rules: tuple[Rule, ...]

    @property
    def maximum(self):
        return 2 * len(self.rooms) + sum(rule.points for rule in self.rules)


KEEP = Tape(
    "The Bell Below Blackwater",
    "At low tide, the causeway to Blackwater Keep shows for a few hours. Your sister asked you "
    "to ring the warning bell before the next spring tide. The villagers still listen for it.",
    {
        "start": Room("The Drowned Gate", "The pointed arch stands knee-deep in eelgrass. You can still make out the old road beneath the water.",
                      "The tide laps against the gate stones.", {"north": "yard", "west": "beach"}),
        "beach": Room("Shingle Bank", "White shells lie in a high line above the reach of the ordinary tide.",
                      "The shingle shifts underfoot.", {"east": "start", "north": "landing"}),
        "landing": Room("Ferry Landing", "The ferryman sits on an upturned boat. His coat is drier than the day warrants.",
                        "The ferryman is still here.", {"south": "beach", "east": "cistern"}),
        "yard": Room("Lower Ward", "Grass grows through the cobbles. The bell tower above the ward has no stair on this side.",
                    "The bell tower throws a narrow shadow.", {"south": "start", "north": "sacristy", "east": "stores", "west": "cistern"},
                    ("A cold draught passes over your knuckles.", "You hear the soft patter of rain.")),
        "stores": Room("Lamp Room", "The north wall is scored by generations of lamp brackets.",
                       "Old soot darkens the wall.", {"west": "yard", "down": Exit("underkeep", "lamp-lit", "The stair is too dark to descend safely.")}),
        "sacristy": Room("Sacristy", "The room smells of closed books. Someone has scrubbed the table clean around a single cup mark.",
                         "The cup mark is still there.", {"south": "yard", "east": "gallery"}),
        "gallery": Room("Flood Gallery", "A row of round windows looks into brown water. The drowned arches are just visible through the glass.",
                        "Water presses against the round windows.", {"west": "sacristy", "north": Exit("vault", "vault-open", "The iron door is locked.")},
                        ("You hear a faint, uneven tick.", "Your breath is briefly visible.")),
        "cistern": Room("Cistern Walk", "A wet stone walk skirts a deep spillway. There is no rail between you and the water.",
                        "The spillway still runs high.", {"west": "landing", "east": "yard", "down": Exit("sluice", "sluice-open", concealed=True)}),
        "sluice": Room("Sluice Chamber", "The back of the spillway is dry. Pale staves mark the height of past floods.",
                       "Water rushes on the other side of the wall.", {"up": Exit("cistern", "sluice-open", "A stone slab seals the stair from above."), "east": "underkeep"}),
        "underkeep": Room("Underkeep", "The brickwork under the keep is newer than the keep itself. Every fourth brick is black.",
                           "The low roof catches the sound of your steps.", {"up": "stores", "west": "sluice"}),
        "vault": Room("Rain Vault", "The vaulted stone sweats. A lead gutter carries the drops to a hole in the floor.",
                      "Drops tick steadily in the lead gutter.", {"south": "gallery", "up": Exit("belfry", "bridge-open", "The belfry stair ends at a folded bridge.")}),
        "belfry": Room("Belfry", "Through the empty louvres you can see the roofs of the village. The next tide is already whitening the outer shoals.",
                       "The village lies at the foot of the tower.", {"down": "vault"}),
    },
    {
        "ferry token": Thing("beach", "The lead disk bears the stamp of an oar.", portable=True),
        "ferryman": Thing("landing", "His eyes follow the far bank.", ("talk to",)),
        "brass key": Thing("landing", "Its bow is cast in the shape of a raindrop.", portable=True, reveal="ferry-trade"),
        "lantern": Thing("stores", "There is still oil in the reservoir.", ("light",), True),
        "tinderbox": Thing("stores", "There is dry tinder under the striker.", portable=True),
        "letter": Thing("sacristy", "The wax seal has cracked in the damp.", ("read",), True),
        "table": Thing("sacristy", "A pale scrape runs along its underside.", ("search",)),
        "silver groat": Thing("sacristy", "The king on the coin has been scratched away.", portable=True, reveal="groat-found"),
        "iron door": Thing("gallery", "It has a brass lock. The keyhole is shaped like a falling drop.", ("open", "unlock")),
        "stone marker": Thing("cistern", "An old flood mark is cut into it. The stone rocks when you touch it.", ("push", "search")),
        "spillway": Thing("cistern", "The current is strong enough to drag you under the keep.", ("listen to",)),
        "keeper's seal": Thing("sluice", "The stone seal is warm from the touch of the running water.", portable=True),
        "winding handle": Thing("underkeep", "A square shaft protrudes from the wood grip.", portable=True),
        "winch": Thing("vault", "The winch has a square socket where its handle should be.", ("turn",)),
        "bell": Thing("belfry", "The clapper is still in place. A white crack ends just short of the rim.", ("ring",)),
    },
    (
        Rule("landing", ("talk to ferryman",),
             '"An oar on lead," says the ferryman. "Bring me that and I have something for you."',
             "ferry-rumour", clue=("give ferry token to ferryman",)),
        Rule("landing", ("give ferry token to ferryman",),
             'The ferryman bites the token and gives you a brass key. "For the rain door."',
             "ferry-trade", ("+ferry token",), "The ferryman holds out his empty hand.", 10, give="ferry token", receive="brass key",
             clue=("unlock iron door with brass key",)),
        Rule("", ("light lantern", "light lantern with tinderbox", "use tinderbox on lantern"),
             "The wick catches. The lantern burns with a steady flame.",
             "lamp-lit", ("+lantern", "+tinderbox"), "You need the lantern and something to strike a light.", 8),
        Rule("", ("read letter",),
             'The keeper writes, "Fit the winding handle from the underkeep into the winch. The bridge is all that stands between you and the bell."',
             "letter-read", points=6, clue=("use winding handle on winch",)),
        Rule("sacristy", ("search table", "look under table"),
             "You work a silver groat loose from a split in the underside of the table. It drops into the dust.",
             "groat-found", points=4),
        Rule("cistern", ("push stone marker", "search stone marker"),
             "The marker pivots. Behind it, a flight of stone steps descends into the sluice chamber.", "sluice-open", points=10),
        Rule("cistern", ("listen", "listen to spillway"),
             "Beneath the roar of the spillway you hear a slower dripping from behind the stone marker.",
             "marker-heard", clue=("search stone marker",)),
        Rule("cistern", ("jump into spillway", "swim spillway"),
             "The water takes your feet from under you. The last thing you hear is the sluice gate beating against its pins.",
             ending="death"),
        Rule("gallery", ("unlock iron door with brass key", "use brass key on iron door", "unlock iron door"),
             "The brass key turns. The iron door swings open.",
             "vault-open", ("+brass key",), "You have nothing that fits the lock.", 12),
        Rule("vault", ("use winding handle on winch", "turn winch with winding handle", "turn winch"),
             "The winch takes up the chain. The folded bridge lowers onto the far stair.",
             "bridge-open", ("+winding handle",), "The winch has no handle.", 14),
        Rule("belfry", ("ring bell", "pull bell"),
             "The first stroke sends birds out of the louvres. Across the water the villagers light their warning fires, one roof at a time.",
             "bell-rung", points=24, ending="won"),
    ),
)


OBSERVATORY = Tape(
    "The Last Meridian",
    "The station keeper sent a single telegram before the high road closed. "
    '"Meridian lens still good. Bring the light down to the valley."',
    {
        "start": Room("The Snow Line", "The road gives out at a stone milestone. Above it the observatory windows are black.",
                      "The old road is filling with snow.", {"north": "court", "west": "shed"}),
        "shed": Room("Cable Shed", "A slack cable enters through a hole above the lintel. The floor slopes towards the valley.",
                     "The slack cable creaks.", {"east": "start", "north": "bunks"}),
        "bunks": Room("Winter Quarters", "The station keeper has folded a blanket over the back of a chair. The chair faces the door.",
                       "One chair faces the door.", {"south": "shed", "east": "court", "north": "kitchen"},
                       ("You hear a faint, irregular ticking.", "You see your breath in the cold air.")),
        "court": Room("Instrument Court", "A ring of low pedestals surrounds a stone circle. Snow has filled the slots where the instruments used to stand.",
                       "Snow gathers on the empty pedestals.", {"south": "start", "west": "bunks", "east": "workshop", "north": "library"}),
        "kitchen": Room("Galley", "The keeper warms her hands above a small blue flame. The kettle is off the boil.",
                         "The keeper looks up from the stove.", {"south": "bunks"}),
        "workshop": Room("Optical Workshop", "A strip of frost lies along each edge of the workbench.",
                         "The workbench is white at the edges.", {"west": "court", "north": Exit("dome", "lamp-charged", "There is no light on the far side of the shutter.")}),
        "library": Room("Transit Library", "The shelves hold a century of records bound in grey cloth. Somewhere a shutter rattles.",
                        "The loose shutter rattles.", {"south": "court", "east": Exit("archive", "archive-open", concealed=True), "west": "balcony"}),
        "balcony": Room("West Walk", "The stone balustrade ends at a sheer drop. Wind has polished the snow over the gap where the stair used to be.",
                        "Wind sweeps across the broken stair.", {"east": "library"}),
        "archive": Room("Cold Archive", "You pass through the shallow space behind the stacks. Cabinet glass is opaque with cold.",
                        "The cabinet glass is still fogged.", {"west": "library"}),
        "dome": Room("The Unlit Dome", "The little light you carry disappears into the black curve of the roof. The rotating platform is at rest.",
                     "The platform waits under the roof.", {"south": "workshop", "up": Exit("platform", "platform-raised", "The ladder falls short of the platform.")}),
        "platform": Room("Meridian Platform", "Through a narrow seam in the roof you can see one star. The brass of the instrument is bitter cold.",
                         "The star is still visible through the seam.", {"down": "dome", "east": "signal"}),
        "signal": Room("Signal Room", "The open slot faces the valley. One pinprick of lamplight burns below.",
                       "The valley is almost entirely dark.", {"west": "platform"}),
    },
    {
        "hand lamp": Thing("shed", "The hand lamp has an empty battery compartment.", ("light",), True),
        "station log": Thing("bunks", "The last page is marked with a strip of red felt.", ("read",)),
        "tea tin": Thing("bunks", "Someone has sealed the tea tin with waxed thread.", portable=True),
        "keeper": Thing("kitchen", "Her wool cap has worn through on one side.", ("talk to",)),
        "dry cell": Thing("kitchen", "The keeper has wrapped the terminals in paper.", portable=True, reveal="keeper-trade"),
        "shelf": Thing("library", "The end shelf has a hinge where the other shelves are bolted.", ("search", "push")),
        "counterweight": Thing("archive", "A ring is set into the weight's flat top.", portable=True),
        "meridian lens": Thing("archive", "The lens is clear except for a small crescent at its rim.", portable=True, reveal="case-open"),
        "lens case": Thing("archive", "The two catches are still sound.", ("open",)),
        "scriber": Thing("workshop", "The handle is worn to the shape of a left hand.", portable=True),
        "lower lever": Thing("dome", "An iron hook hangs from the lever's chain. The platform needs weight on the far end.", ("pull",)),
        "lens bracket": Thing("platform", "Two springs hold a circular space open. A lens of the right size would fit.", ("examine",)),
        "signal shutter": Thing("signal", "In the open position the shutter would send the beam down to the valley.", ("open", "pull")),
        "broken stair": Thing("balcony", "Only one tread remains. It is slick with old ice."),
    },
    (
        Rule("bunks", ("read station log",),
             'The last entry reads, "The spare lens is behind the hinged shelf. Use the counterweight on the lower lever. The lens goes in the bracket above."',
             "log-read", points=6, clue=("search shelf", "use counterweight on lower lever", "use meridian lens on lens bracket")),
        Rule("kitchen", ("talk to keeper",),
             '"I have a fresh dry cell," says the keeper. "Have you seen the tea tin? I daren’t leave this stove."',
             "keeper-rumour", clue=("give tea tin to keeper",)),
        Rule("kitchen", ("give tea tin to keeper",), 'She puts the kettle back on and presses a dry cell into your palm.',
             "keeper-trade", ("+tea tin",), "The keeper is still waiting for her tea.", 10, give="tea tin", receive="dry cell",
             clue=("use dry cell on hand lamp",)),
        Rule("", ("use dry cell on hand lamp", "light hand lamp", "light hand lamp with dry cell"),
             "The hand lamp throws a bright circle of light.",
             "lamp-charged", ("+dry cell", "+hand lamp"), "The lamp needs a dry cell.", 8, give="dry cell"),
        Rule("library", ("search shelf", "push shelf"),
             "The end shelf swings out. A narrow opening leads east behind the stacks.", "archive-open", points=10),
        Rule("archive", ("open lens case",), "The case opens. A meridian lens lies on a bed of felt.", "case-open", points=6),
        Rule("dome", ("use counterweight on lower lever", "pull lower lever with counterweight", "pull lower lever"),
             "You hook the weight to the chain. The platform rises until the ladder meets its rim.",
             "platform-raised", ("+counterweight",), "The platform scarcely moves. The chain needs a counterweight.", 12, give="counterweight"),
        Rule("platform", ("examine lens bracket", "inspect lens bracket"),
             "Two springs hold a circular space open. A lens of the right size would fit.",
             "bracket-examined", clue=("use meridian lens on lens bracket",)),
        Rule("platform", ("use meridian lens on lens bracket",),
             "You fit the lens between the two springs. A still, white beam follows the meridian.",
             "lens-fitted", ("+meridian lens",), "The bracket is empty.", 12, give="meridian lens"),
        Rule("signal", ("open signal shutter", "pull signal shutter"),
             "You open the shutter. Down in the valley, the beam picks out the curve of the road all the way to the first lit window.",
             "signal-sent", ("lens-fitted",), "You peer through a crack in the shutter. No light reaches it.", 24, ending="won"),
        Rule("balcony", ("cross broken stair", "climb broken stair"),
             "The last tread breaks loose. For a moment the snow is above you.",
             ending="death"),
    ),
)

TAPES = (KEEP, OBSERVATORY)
