"""
Chromadrop core for the DCC plugins (Blender, Cinema 4D, Houdini, 3ds Max).

Pure Python, no numpy and no host API, so every plugin ships the same file.
Color math, extraction, naming and file checks match the web app:
https://kumodot.github.io/Chromadrop/

By Marcelo Souza / Kumodot.art (@Msouza3d). Support: https://ko-fi.com/msouza3d

An image is always (width, height, bytes RGBA 8-bit display sRGB, top row first).
"""
import json
import math
import os
import re
import unicodedata

VERSION = "0.1.4"
SITE = "https://kumodot.github.io/Chromadrop/"
CREDIT = "Marcelo Souza / Kumodot.art"
HANDLE, INSTAGRAM = "@Msouza3d", "https://instagram.com/msouza3d"
KOFI = "https://ko-fi.com/msouza3d"
TITLE_MAX, NAME_MAX, COLOR_MAX, STOP_MAX = 20, 32, 256, 32
FILE_MAX = 20 * 1024 * 1024
IMAGE_MAX = 1024        # hosts downscale to this before handing an image over

# ---------------------------------------------------------------- text safety
# Names come from files anyone can write: keep one short line of letters, numbers and - _ . , & # +
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_text(value, limit=NAME_MAX):
    if not isinstance(value, (str, int, float)):
        return ""
    s = unicodedata.normalize("NFC", str(value))
    s = "".join(c if (c.isalnum() or c in "-_.,&#+") else " " for c in s)
    return " ".join(s.split())[:limit].strip()


# ---------------------------------------------------------------- color math
def s2l(v):
    v /= 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def l2s(v):
    v = min(1.0, max(0.0, v))
    return 255.0 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)


S2L = [s2l(i) for i in range(256)]
M_709_TO_AP1 = ((0.6130974, 0.3395231, 0.0473795),
                (0.0701937, 0.9163539, 0.0134524),
                (0.0206156, 0.1095698, 0.8698146))


def to_hex(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


def from_hex(text):
    return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))


def srgb01(rgb):
    return tuple(v / 255.0 for v in rgb)


def linear(rgb):
    return tuple(S2L[v] for v in rgb)


def acescg(rgb):
    l = linear(rgb)
    return tuple(sum(m[i] * l[i] for i in range(3)) for m in M_709_TO_AP1)


def from_linear(lin):
    return tuple(int(round(l2s(v))) for v in lin)


def _cbrt(v):
    return math.copysign(abs(v) ** (1 / 3.0), v)


def lab(r, g, b):
    R, G, B = s2l(r), s2l(g), s2l(b)
    x = (R * 0.4124564 + G * 0.3575761 + B * 0.1804375) / 0.95047
    y = R * 0.2126729 + G * 0.7151522 + B * 0.0721750
    z = (R * 0.0193339 + G * 0.1191920 + B * 0.9503041) / 1.08883
    x, y, z = [_cbrt(t) if t > 0.008856 else 7.787 * t + 16 / 116.0 for t in (x, y, z)]
    return (116 * y - 16, 500 * (x - y), 200 * (y - z))


def oklab(rgb):
    R, G, B = linear(rgb)
    l = _cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B)
    m = _cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B)
    s = _cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def dist2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def luminance(rgb):
    l = linear(rgb)
    return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2]


def ink(rgb):
    """Readable text color on top of rgb."""
    return (17, 17, 17) if luminance(rgb) > 0.35 else (255, 255, 255)


FORMATS = (("hex", "HEX"), ("rgb", "RGB 0-255"), ("srgb", "sRGB 0-1"), ("linear", "Linear 0-1"),
           ("aces", "ACEScg"), ("vex", "VEX (linear)"), ("python", "Python (linear)"))


def format_color(rgb, fmt, decimals=3):
    if fmt == "hex":
        return to_hex(rgb)
    if fmt == "rgb":
        return "%d, %d, %d" % tuple(rgb)
    vals = {"srgb": srgb01, "aces": acescg}.get(fmt, linear)(rgb)
    text = ", ".join("%.*f" % (decimals, v) for v in vals)
    return {"vex": "{%s}", "python": "(%s)"}.get(fmt, "%s") % text


# ---------------------------------------------------------------- names (same list as the web app)
# Sources: xkcd color survey (CC0) and color-name-list "short" by David Aerne / meodai (MIT)
_NAME_DATA = (
    "abloom:f1cbcd,abyssal:404c57,acai:48295b,acid:00ff22,acorn:7f5e50,acropolis:f8e2ca,adobe:bd6c48,airborne:a2c2d"
    "0,airy:dae6e9,alaska:dadad1,algae:54ac68,alligator:886600,almond:eddcc8,alpaca:f9ede2,aluminium:848789,amarett"
    "o:ab6f60,amazon:387b54,amber:feb308,ambrosia:c6e1bc,amethyst:9b5fc0,anchovy:756f6b,annatto:8c5341,anthracite:2"
    "8282d,antiguan:bddfd8,antique:8b846d,apple:6ecb3c,apricot:ffb16d,apricotta:d8a48f,aqua:13eac9,aquamarine:04d8b"
    "2,aquarius:2db0ce,aquatic:99c1cc,arancio:ff7013,archaeology:6e6a5e,arctic:648589,argent:888888,argento:cecac3,"
    "ariel:aed7ea,armadillo:484a46,armour:74857f,armoury:6a6b65,arrowwood:b3861e,arsenic:3b444b,artichoke:8f9779,ar"
    "ugula:75ad5b,ash:bebaa7,asparagus:77ab56,asphalt:130a06,aster:867ba9,astral:376f89,athena:dcd7cc,atlantis:3361"
    "72,aubergine:3d0734,auburn:9a3001,aurora:ebd147,autumnal:ad5928,avocado:90b134,aztec:293432,azul:1d5dec,azulad"
    "o:211d49,azure:069af3,azureno:8fa0d5,backyard:879877,baklava:efb435,ballerina:f2cfdc,ballet:f7d5d4,balsamico:1"
    "30d07,baltic:279d9f,bambino:8edacc,banana:ffff7e,bancha:666a47,bangalore:bbaa88,barbarossa:a84734,barbecue:c26"
    "157,barbera:8b031c,barberry:ee1133,bark:5f5854,barolo:71000e,basil:879f84,bay:b3e2d3,becquerel:4bec13,beekeepe"
    "r:f6e491,beer:fcaa12,beeswax:e9d7ab,begonia:fa6e79,beige:e6daa6,bejewelled:25a26f,belladonna:220011,bellflower"
    ":5d66aa,bellini:f4c9b1,beluga:eff2f1,bengal:cc974d,berber:d8cfb6,bergamot:95c703,bermuda:1b7d8d,bermudagrass:6"
    "bc271,berry:990f4b,bianca:f4efe0,biscuit:feedca,bison:6e4f3a,bisque:ffe4c4,bittersweet:fea051,black:000000,bla"
    "ckberry:43182f,blackout:0e0702,blackwater:545663,blanco:ebeae5,blazing:e94e41,blond:faf0be,blossom:fee9d8,blue"
    ":0343df,bluebell:333399,blueberry:464196,bluebonnet:1c1cf0,bluegreen:017a79,bluegrey:85a3b2,bluetiful:3c69e7,b"
    "lush:f29e8e,boa:7f7755,bolognese:bb4400,bone:e0d7c6,bonfire:f78058,bonsai:787b54,bookworm:ebe3de,bordeaux:7b00"
    "2c,botanical:4d6e2f,botanist:9ad28c,botticelli:b70272,boulevardier:d40701,bourbon:af6c3e,brandy:dcb68a,brass:b"
    "5a642,breeze:aec9ea,breezy:c2dde6,brick:a03623,bride:efe7eb,brilliance:fdfdfd,brisket:6e4534,broccoli:87b364,b"
    "ronze:a87900,bronzed:dd6633,broom:eecc24,brown:653700,brownie:964b00,brownstone:785441,brume:c6c6c2,brunette:6"
    "64238,bruschetta:b2654e,bubblegum:ff6cb5,bubbles:e7feff,buckeye:674834,bucolic:1b6634,buff:fef69e,bullfrog:8a9"
    "66a,bumblebee:ffc82a,burgundy:610023,burned:520b00,burrito:eed7c1,butter:ffff81,butterbeer:af7934,buttercream:"
    "efe0cd,buttered:ece2b7,buttermelon:fff7db,buttermilk:fffee4,butternut:ffa177,butterscotch:fdb147,butterum:c68f"
    "65,buttery:ffc283,buzz:f0c641,cabaret:cd526c,cabbage:87d7be,cactus:5b6f55,cajeta:c46d29,calabrese:f4a6a3,calyp"
    "so:3d7188,camel:c69f59,camellia:f6685a,cameo:f2debc,camo:7f8f4e,campanula:3473b7,campfire:ce5f38,canary:fdff63"
    ",candlelight:fcd917,candy:ff9b87,cantaloupe:ffd479,capers:897a3e,caponata:822a10,cappuccino:704a3a,capri:00bff"
    "f,caramel:af6f09,caramelise:d58a37,carbon:333333,cardamom:aaaa77,cardboard:c19a6c,cardinal:c41e3a,caribbean:ca"
    "f0e5,caribou:816c5e,carmine:9d0216,carnation:fd798f,carnivore:991111,carona:fba52e,carpaccio:e34234,carrot:fd6"
    "f3b,cascara:ee4433,cashmere:d1b399,castaway:6dbac0,catfish:657d82,cathedral:acaaa7,catnip:80aa95,cauliflower:e"
    "be5d0,caveman:625c58,caviar:2b2c30,cayenne:941100,celadon:befdb7,celery:c1fd95,celestial:007894,cement:a5a391,"
    "ceramic:fcfff9,cerise:de0c62,cerulean:0485d1,chalet:c29867,champagne:e9d2ac,channel:f1c3c2,chanterelle:ffc66e,"
    "chantilly:edb8c7,charcoal:343837,charm:d0748b,chartreuse:c1f80a,cheddar:ee9a09,cheese:ffa600,cheesecake:fffcda"
    ",cherry:cf0234,cherryade:b22743,chestnut:742802,chickadee:ffcf65,chimaera:74626d,chinotto:554747,chipmunk:cfa1"
    "4a,chocoholic:993300,chocolate:3d1c02,chorizo:aa0011,chrome:e1dfe1,chutney:9f5e4e,cigar:7d4e38,cinder:242a2e,c"
    "innamon:ac4f06,cinnapink:a6646f,citadel:6a7f8b,citrus:9fb70a,cityscape:dae3e7,clairvoyant:480656,claret:680018"
    ",clay:b66a50,clementine:e96e00,cloudless:d6eafc,clover:008f00,cobalt:1e488f,cockatoo:58c8b6,cocoa:875f42,cocol"
    "oco:aa8f7a,coconut:965a3e,cocoon:dedbcc,coffee:a6814c,cognac:d48c46,cola:3c2f23,concord:827f79,concrete:d2d1cd"
    ",conifer:b1dd52,conker:b94e41,copacabana:006c8d,copper:b66325,copperhead:d68755,coquelicot:ff3800,coral:fc5a50"
    ",corbeau:111122,corn:fbec5d,cornflake:f0e68c,cornflower:6a79f7,cornsilk:fff8dc,corona:ffb437,cortex:a99592,cos"
    "mic:b8b9cb,couch:4e2a20,countryside:a4a404,couscous:ffe29b,cousteau:55a9d6,cowboy:443736,coyote:dc9b68,cranber"
    "ry:9e003a,cream:ffffc2,creamy:efe8db,creme:ffffb6,creole:393227,crepe:d4bc94,crepuscular:e7dcce,crimson:8c000f"
    ",crisps:e2bd67,croissant:c4ab86,crow:180614,crucible:555b59,crystal:a7d8de,cucumber:006400,cumin:a58459,cumulu"
    "s:f3f3e6,curry:d6a332,currywurst:ddaa33,custard:fffd78,cuttlefish:7fbbc2,cyan:00ffff,cyberpink:ff2077,cypress:"
    "585d40,daffodil:ffff31,dandelion:fedf08,darkblue:030764,darkgreen:054907,deer:ba8759,denim:3b638c,desert:ccad6"
    "0,diamond:faf7e2,diesel:322c2b,dill:6f7755,dirt:8a6e45,dogwood:faeae2,dolphin:86c4da,dove:b3ada7,drab:828344,d"
    "ragonfly:314a76,driftwood:a67a45,droplet:aaddff,drover:fbeb9b,dumpling:f7ddaa,dune:d5c0a1,dusk:4e5481,dust:b29"
    "96e,dynamite:ff4422,eagle:a26c36,earth:a2653e,earthbound:a48a80,earthworm:c3816e,ebony:313337,eclipse:3f3939,e"
    "cological:677f70,ecru:feffca,edamame:9ca389,eggnog:fdea9f,eggplant:380835,eggshell:ffffd4,eigengrau:16161d,ele"
    "ctra:55b492,emerald:01a049,eminence:6e3974,empress:7c7173,endive:cee1c8,endo:5da464,enoki:f8faee,envy:8ba58f,e"
    "pink:dd33ff,equestrienne:a07569,escalope:cc8866,escargot:fff1d8,espresso:4e312d,estragon:a5af76,ether:98b2b4,e"
    "ucalyptus:329760,everglade:264334,evergreen:05472a,extraviolet:661188,eyeball:fffbf8,falafel:aa7711,fandango:b"
    "53389,fatback:fff7ed,fawn:cfaf7b,feather:dad9ce,featherbed:afcbe5,fedora:625665,feijoa:a5d785,fennelly:9a9e80,"
    "fern:63a950,ferntastic:71ab62,fernweh:977b2f,feta:dbe0d0,ficus:3b593a,fiesta:edd8d2,fiord:4b5a62,fire:8f3f2a,f"
    "ireball:ce2029,firebug:cd5c51,firecracker:f2643a,firewatch:ee8866,fizz:b1dbaa,flame:e25822,flamenco:ea8645,fla"
    "n:f6e3b4,flashlight:f9eed6,flirt:7a2e4d,flood:6677bb,flora:73fa79,fluorescence:89d178,fog:d6d7d2,fogtown:eef0e"
    "7,foil:c0c3c4,foliage:95b388,fondant:f4e2cf,fondue:fdf5c4,forest:0b5509,forester:9aa77c,forestial:007733,fores"
    "try:2f441f,fox:ca4e33,framboise:e40058,freefall:565266,fresco:f4dbd9,frog:58bc08,frost:e1e4c5,frostbite:acfffc"
    ",fuchsia:ed0dd9,fuego:ee5533,furnace:dd4124,fusilli:f1e8d6,futon:edf6db,galaxea:2e305e,gardenia:f1e8df,gazelle"
    ":947e68,gecko:9d913c,ghost:c0bfc7,gin:d9dfcd,ginger:b06500,gingerbread:8c4a2f,giraffe:fefe33,glacier:78b1bf,gl"
    "assmith:46b5c0,glowlight:fff6b9,goddess:d0e1e8,gold:dbb40c,goldbricker:c5a049,golden:f5bf03,goldenrod:fac205,g"
    "oldfinch:f8e462,goldfish:f2ad62,goldie:c89d3f,goldilocks:fff39a,gothic:698890,granite:746a5e,granola:f5ce9f,gr"
    "ape:6c3461,grapefruit:fd5956,graphite:383428,grass:5cac2d,grasshopper:77824a,grauzone:85a3b2,gravlax:ec834f,gr"
    "een:15b01a,greenblue:23c48b,greenfinch:bda928,greenhorn:b2cc9a,greenhouse:3e6334,grey:929591,greybeard:d4d0c5,"
    "greyblue:77a1b5,greystone:b7b9b5,grilled:633f2e,grisaille:91979f,grizzly:885818,guacamole:95986b,gull:918c8f,g"
    "unmetal:536267,gunsmoke:7a7c76,haiti:2c2a35,halloween:fe653c,halo:e2c392,havana:3b2b2c,haystack:cfac47,hazel:8"
    "e7618,hazelnut:a8715a,hazelwood:fff3d5,heather:a484ac,heliotrope:d94ff5,helium:eae5d8,hemp:987d73,herbal:29ab8"
    "7,herbalist:969e86,herbivore:88ee77,heron:6a6887,hibernation:6f5166,hibiscus:b6316c,hickory:b7a28e,highlander:"
    "3a533d,highlands:449084,himalaya:736330,hinterland:616c51,hive:ffff77,hollandaise:ffee44,homegrown:63884a,home"
    "world:2299dd,honey:ae8934,honeycomb:ddaa11,honeydew:f0fff0,honeypot:ffc863,honeysuckle:e8ed69,horizon:648894,h"
    "orseradish:e6dfc4,hotspot:ff4433,hourglass:e5e0d5,hummus:eecc99,hunter:33534b,hurricane:8b7e77,hydro:49747f,ib"
    "is:f4b3c2,ice:d6fffa,iceberg:dae4ee,icebreaker:b7c2cc,iguana:878757,imperial:602f6b,incense:af9a7e,inchworm:b2"
    "ec5d,indiglow:301885,indigo:380282,indochine:9c5b34,infrared:fe486c,infusion:c8d0ca,inkblot:393f4b,inkjet:4455"
    "6b,iridescent:3a5b52,iris:6258c4,iron:5e5e5e,ironside:7e8082,ivory:ffffcb,ivy:277b74,jacuzzi:007cac,jade:1fa77"
    "4,jaffa:e27945,jaguar:29292f,jakarta:efddc3,jambalaya:f7b572,jasmine:fff4bb,java:259797,jazz:5f2c2f,jewel:1368"
    "43,jumbo:878785,jungle:00a466,jupiter:e1e1e2,kabuki:a73a3e,kabul:6c5e53,kale:648251,kashmir:6f8d6a,kathmandu:a"
    "d9a5d,kefir:d5d5ce,kelp:4d503c,ketchup:9a382d,khaki:aaa662,kilimanjaro:3a3532,kimchi:ed4b00,kimono:6d86b6,kind"
    "leflame:e9967a,kirsch:b2132b,kiwi:9cef43,koi:d2663b,kombucha:d89f66,koromiko:feb552,labrador:f2ecd9,lagoon:4b9"
    "b93,laguna:36a5c9,laksa:e6bf95,lama:e0bb95,langoustine:dc5226,latte:c5a582,lava:cf1020,lavender:c79fef,lead:21"
    "2121,leaf:71aa34,leafy:679b6a,leapfrog:41a94f,leather:ac7434,leek:98d98e,lemon:fdff52,lemonade:efe499,lemongra"
    "ss:999a86,liaison:8c3f52,lichen:8fb67b,lifeguard:e50000,lightblue:7bc8f6,lightgreen:76ff7b,lighthouse:f3f4f4,l"
    "ilac:cea2fd,lily:c19fb3,lima:a9f971,lime:aaff32,limestoned:a7cca4,limon:f7eb73,limonana:11dd66,limoncello:bfff"
    "00,linen:faf0e6,lion:c19a62,lionheart:cc2222,lipstick:d5174e,liquorice:0a0502,liver:654a46,lizard:7b6943,lobst"
    "er:bb240c,lollipop:d91e3f,lonestar:522426,lotion:fefdfa,lox:ec9079,lumberjack:9d4542,luna:d4d8ce,lush:c5bda0,l"
    "ynx:604d47,macadamia:e1ccaf,macaroni:f3d085,macaroon:b38b71,macau:46c299,machinery:9999aa,madras:473e23,magent"
    "a:c20078,magentle:aa11aa,magma:ff4e01,magnesium:c1c2c3,magnet:525054,magnetic:b2b5af,magnolia:fff9e4,maharaja:"
    "3f354f,mahogany:4a0100,maize:f4d054,maizena:fbec5e,majesty:673e6e,malibu:66b7e1,mallard:254855,malt:ddcfbc,mam"
    "ba:766d7c,mandarin:f37a48,mango:ffa62b,mangrove:757461,manhattan:e2af80,manilla:fffa86,mantis:74c365,maraschin"
    "o:ff2600,marigold:fcc006,marina:5a88c8,marine:042e60,maritime:bdcfea,maroon:650021,mars:ad6242,marshland:2b2e2"
    "6,marshmallow:f0eee4,martian:aea132,martini:b7a8a3,masala:57534b,mascarpone:ece6d4,matterhorn:524b4b,mauve:ae7"
    "181,mauvelous:d6b3c0,mayonnaise:f6eed1,meat:f08080,meatloaf:663311,medallion:c3a679,mediterranea:39636a,medlar"
    ":d5d7bf,melanzane:342931,melon:ff7855,melondrama:ee8170,mercurial:b6b0a9,mercury:ebebeb,merguez:650021,meringu"
    "e:f3e4b3,merino:e1dbd0,merlot:730039,metal:babfbc,metallic:bcc3c7,meteor:bb7431,meteorite:4a3b6a,metropolis:61"
    "584f,microchip:babcc0,midnight:03012d,midori:2a603b,milk:fdfff5,mimosa:f5e9d5,mindaro:daea6f,minestrone:c72616"
    ",ming:407577,mink:8a7561,mint:9ffeb0,mintnight:7cbbae,mistletoe:8aa282,moccasin:fbebd6,mocha:9d7651,mochaccino"
    ":945200,mochito:8efa00,mohalla:a79b7e,mojito:e4f3e0,molasses:574a47,mole:392d2b,monstera:5f674b,monza:c7031e,m"
    "oonbeam:c2b8ae,moonlight:f6eed5,moonraker:c0b2d7,moonscape:806b77,moonwalk:bebec4,moorland:a6ab9b,morel:73645c"
    ",morocco:b67267,morrel:ac8f6c,mosque:005f5b,moss:769958,mosslands:779966,mossy:857349,moth:cbc1a2,motherland:b"
    "cb667,mothy:cebbb3,mud:735c12,muddy:a13905,muesli:9e7e53,mulberry:920a4e,mule:827b77,murasaki:4f284b,murmur:c7"
    "cfc7,mushroom:ba9e88,mustang:5e4a47,mustard:ceb301,mykonos:387abe,myrtle:21421e,nacho:ffcb5d,namibia:7c6d61,na"
    "ture:bfd5b3,nautical:2e4a7d,nautilus:273c5a,naval:41729f,navy:01153e,nebula:a104c3,nectar:ecdacd,nectarine:ff8"
    "656,negroni:eec7a2,neptune:007dac,nero:252525,netherworld:881111,nettle:bbac7d,nickel:929292,nightfall:43535e,"
    "nightlife:27426b,nightwalker:161d3b,nile:afb982,nippon:bc002c,nirvana:a2919b,nocturnal:767d86,nocturne:344d58,"
    "noir:312b27,nomad:a19986,noodles:f9e3b4,northwind:cee5e9,norway:a4b88f,nougat:ae8a78,nugget:bc9229,nutmeg:7e4a"
    "3b,nylon:e9e3cb,oakwood:bda58b,oasis:0092a3,oatmeal:c9c1b1,oblivion:000435,obsidian:445055,ocean:017b92,ocher:"
    "bf9b0c,ochre:bf9005,ocre:c69c04,oil:313330,olive:6e750e,omgreen:8ca891,onsen:66eebb,onyx:464544,opal:aee0e4,op"
    "era:816575,orange:f97306,orangered:fe420f,orbital:6d83bb,orchid:c875c4,organic:747261,oriole:ff8008,outback:c9"
    "a375,overgrown:88dd00,overgrowth:88cc33,oxblood:800020,oyster:e3d3bf,pacific:24646b,paella:dcc61f,palladian:ee"
    "e9df,palm:afaf5e,pancake:f7d788,panela:9b5227,panorama:327a88,pansy:f75394,papaya:fe985c,paprika:7c2d37,papyru"
    "s:999911,paradiso:488084,parchment:fefcaf,parfait:c8a6a1,parmesan:ffffdd,pasta:f7dfaf,pastrami:e87175,pastry:f"
    "8deb8,patina:66d0c0,patisserie:eddbc8,pea:a4bf20,peach:ffb07c,peanut:7a4434,pear:cbf85f,pearl:eae0c8,pearly:f4"
    "e3df,pebble:9d9880,pecan:a67253,pedigrey:8f8e8c,peekaboo:e6dee6,pelati:ff3333,pelican:c1bcac,peppermint:d7e7d0"
    ",pepperoni:aa4400,pergament:bfa58a,periwinkle:8e82fe,permafrost:98eff9,persimmon:e59b34,peru:cd853f,pesto:c1b2"
    "3e,petrichor:66cccc,petrified:8b8680,petrol:005f6a,phantom:6e797b,pheasant:c17c54,philodendron:116356,pi:31415"
    "9,picante:a04933,pickled:b3a74b,pigeon:a9afaa,piglet:ffc0c6,pilsener:f8f753,pimento:dc5d47,pine:2b5d34,pineapp"
    "le:563c0d,pink:ff81c0,pinkling:eb84f5,pinky:fc86aa,pistachio:c0fa8b,pita:f5e7d2,pizza:bf8d3c,plantation:3e594c"
    ",plaster:eaeaea,platinum:e5e4e2,plum:580f41,plummy:675a75,plunge:035568,poblano:077f1b,polar:e5f2e7,polenta:ef"
    "c47f,pollen:eeeeaa,pollination:eedd66,pomegranate:b53d45,pomodoro:c30232,pompelmo:ff6666,pony:c6aa81,poolside:"
    "bee0e2,popcorn:f7d07a,poppy:c23c47,porcelain:dddcdb,porcini:d9ae86,poseidon:143c5d,powdered:f9f2e7,prairie:0b9"
    "d6a,primavera:6fa77a,primrose:d6859f,prismarine:117777,promenade:f8f6df,prosciutto:e0b4a4,prosecco:fad6a5,prun"
    "e:701c11,prunella:864788,puce:a57e52,pulp:e18289,puma:96711c,pumpernickel:6c462d,pumpkin:e17701,punch:dc4333,p"
    "urple:7e1e9c,purplish:94568c,putty:beae8a,pyramid:9f7d4f,quercitron:e5b03d,quicksand:ac9884,quicksilver:a6a6a6"
    ",quince:d4cb60,radish:a42e41,rainforest:009a70,rajah:fbab60,rampart:bcb7b1,rapeseed:c19a13,raspberry:b00149,ra"
    "ven:0b0b0b,red:e50000,redstone:e46b71,ridgeback:ef985c,ripasso:94312f,riverbed:86bebe,roasted:785246,roastery:"
    "692302,romesco:f48101,rosa:fe86a4,rose:cf6275,rosecco:eebbdd,rosemary:405e5c,rosetti:cf929a,rosewater:f6dbd8,r"
    "osewood:65000b,rouge:ab1239,royal:0c1793,royalty:5930a9,ruby:ca0147,rum:716675,russet:a13905,rust:a83c09,saffl"
    "ower:fdae44,saffron:feb209,saffronaut:932a25,sage:87ae73,sailor:445780,sakura:dfb1b6,salametti:e25e31,salami:8"
    "20000,salmon:ff796c,salt:efede6,salted:ebeadc,salvia:a8b59e,samba:aa262b,sand:e2ca76,sandstone:c9ae74,sandstor"
    "m:ecd540,sandworm:fce883,sandy:f1da7a,sapling:a3c05a,sappanwood:9e3d3f,sapphire:2138ab,saturn:fae5bf,sauerkrau"
    "t:eee0b9,scampi:6f63a0,scarlet:be0119,sea:3c9992,seaborn:85c2b2,seafarer:204d68,seafoam:80f9ad,seashell:fff5ee"
    ",seaside:66a4b0,seaweed:18d17b,seedling:c0cba1,semolina:c7ab8b,sepia:985e2b,sesame:baa38b,shadows:6b6d6a,shamr"
    "ock:01b44c,shark:cadcde,sheaf:d2ae84,shiitake:a5988a,shipmate:7aa3cc,shipwreck:968772,shipyard:4f6f85,shore:81"
    "d5c6,shortbread:f5e6d3,shrimp:e29a86,sienna:a9561e,signal:cc0002,silkworm:eeeecc,silver:c5c9c7,silverback:cbcb"
    "cb,silverfish:8d95aa,silverplate:c2c0ba,siren:69293b,sky:82cafc,skyscraper:d3dbe2,skyvory:dcd7cd,slate:516572,"
    "slumber:2d517c,smalt:003399,smokescreen:5e5755,smoky:605d6b,smouldering:b6321e,snow:fffafa,snowflake:eff0f0,sn"
    "owman:fefafb,soba:d1b49f,solar:fbeab8,sombrero:b39c8c,sooty:141414,sour:e5edb5,spa:ceece7,spacescape:222255,sp"
    "earmint:1ef876,sphinx:a99593,spiced:bb715b,spicy:ff1111,splashdown:d4e8d8,sprouted:f3d48b,spruce:0a5f38,squash"
    ":f2ab15,sriracha:f56961,star:ffe500,stardust:ddd3ae,stargazer:3f5865,stargazing:414549,starstruck:4664a5,statu"
    "ary:9ea4a5,steam:dddddd,steel:738595,stellar:46647e,sterling:d1d4d1,stone:ada587,stonewash:74819a,stoplight:dd"
    "1111,storm:000b44,stormy:b0bcc3,straw:fcf679,strawberry:fb2943,stroopwafel:a86f48,submerged:4a7d82,subnautical"
    ":012253,succulents:007744,sugarwinkle:fdc5e3,sulphur:cab012,sulphuric:eeed56,summit:8bb6b8,sunbathed:f5dd98,su"
    "nbeam:f5edb2,sunburst:f5b57b,sunflower:ffc512,sunlight:ebcd95,sunray:e3ab57,sunspill:ddc283,superstar:ffcc11,s"
    "wamp:698339,tabasco:a02712,taco:f3c7b3,tamahagane:3b3f40,tan:d1b26f,tandoori:bb5c4d,tangerine:ff9408,tapioca:d"
    "ac9b9,tatami:deccaf,taupe:b9a281,taupedo:baaea8,tea:65ab7c,teak:ab8953,teakwood:8d7e6d,teal:029386,teardrop:d1"
    "eaea,telemagenta:aa22cc,tempest:79839b,terracotta:ca6641,terrestrial:276757,thalassa:53b1ba,thunderbird:923830"
    ",thunderbolt:fdefad,thundercloud:698589,thunderdome:f6f3a7,tiger:be9c67,tin:919191,toad:748d70,toadstool:b8282"
    "f,tobacco:684f3c,toffee:755139,tofu:e6e5d6,tomato:ef4026,tonkatsu:edac36,topaz:13bbaf,torchlight:ffc985,toread"
    "or:cd123f,tortilla:efdba7,tostada:e3c19c,toupe:c7ac7d,treetop:91b6ac,trout:4c5356,tulip:ff878d,tuna:46494e,tur"
    "f:415b36,turquoise:06c2ac,turtle:523f31,tuscan:fbd5a6,tutu:f8e4e3,tuxedo:3f3c43,twilight:4e518b,ultraberry:770"
    "088,ultramarine:2000b1,umber:b26400,umbra:211e1f,underclover:428c49,underground:665a51,underworld:1e231c,vanil"
    "la:f3e5ab,vaporised:cbf4f8,vaporwave:ff66ee,vapour:f0ffff,vegetarian:22aa00,vegetation:5ccd97,velvet:750851,ve"
    "nus:eed053,verde:7fb383,verdigris:43b3ae,vermicelles:dabe82,vermilion:f4320c,vermillion:f4320c,verminal:55cc11"
    ",viking:4db1c8,vinaigrette:efdaae,vineyard:819e84,vintage:847592,viola:966ebd,violet:9a0eea,viridian:1e9167,vo"
    "id:050d25,volt:ceff00,vulcan:36383c,vulcanised:424443,waikiki:218ba0,walkway:a3999c,walnut:773f1a,walrus:999b9"
    "b,warrior:7d685b,wasabi:afd77f,wasteland:9c8855,water:d4f1f9,waterfall:3ab0a2,watermelon:fd4659,waterworld:007"
    "18a,wave:a5ced5,wavelet:7dc4cd,wax:ddbb33,waxwing:c0c2c0,weissbier:b3833b,whale:7c8181,wheat:fbdd7e,whirlpool:"
    "a5d8cd,whiskers:f6f1e2,whiskey:d29062,whisky:c2877b,white:ffffff,wilderness:8f886c,wildfire:ff8833,windfall:84"
    "a7ce,windjammer:62a5df,windstorm:6d98c4,windy:bdd1d2,wine:80013f,wineberry:663366,wintergreen:20f986,wintermin"
    "t:94d2bf,wisteria:a87dc2,wizard:4d5b88,wolfram:b5b6b7,woodgrain:996633,woodhaven:9e7b6c,woven:e0d1a0,wreath:76"
    "856a,yakitori:ecab3f,yellow:ffff14,yellowgreen:bbf90f,yolk:eec701,yucca:75978f,zen:cfd9de,zenith:497a9f,zinc:9"
    "2898a,zoodles:b8bf71,zucchini:17462e"
)
_names = []


def name_for(rgb, taken=()):
    if not _names:
        for entry in _NAME_DATA.split(","):
            n, h = entry.split(":")
            _names.append((n, oklab(from_hex("#" + h))))
    here, best, bd = oklab(rgb), "color", 1e9
    for n, o in _names:
        if n in taken:
            continue
        d = dist2(here, o)
        if d < bd:
            best, bd = n, d
    return best


# ---------------------------------------------------------------- data
class Color(object):
    """rgb: 0-255 ints. auto: found by extract(). u, v: place on the image (0-1) or None."""
    __slots__ = ("rgb", "name", "named", "auto", "weight", "u", "v")

    def __init__(self, rgb, name="", named=False, auto=False, weight=None, u=None, v=None):
        self.rgb = tuple(min(255, max(0, int(round(x)))) for x in rgb)
        self.name, self.named, self.auto, self.weight, self.u, self.v = name, named, auto, weight, u, v

    @property
    def hex(self):
        return to_hex(self.rgb)


class Palette(object):
    """stops: gradient as [(pos 0-1, rgb)], empty when there is none."""

    def __init__(self, name="Palette", colors=None, stops=None):
        self.name, self.colors, self.stops = name, colors or [], stops or []

    def auto_names(self):
        taken = set(c.name.lower() for c in self.colors if c.named)
        for c in self.colors:
            if not c.named:
                c.name = name_for(c.rgb, taken)
                taken.add(c.name)

    def gradient(self):
        """The stored gradient, or the palette spread evenly."""
        if len(self.stops) > 1:
            return list(self.stops)
        n = min(len(self.colors), STOP_MAX)
        if n < 2:
            return [(0.0, self.colors[0].rgb), (1.0, self.colors[0].rgb)] if n else []
        return [(i / float(n - 1), c.rgb) for i, c in enumerate(self.colors[:n])]


# ---------------------------------------------------------------- .cdrop files
class CdropError(Exception):
    pass


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _clean_palette(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("colors"), list):
        return None
    colors = []
    for c in raw["colors"]:
        if not isinstance(c, dict) or not isinstance(c.get("hex"), str) or not _HEX.match(c["hex"]):
            continue
        name = clean_text(c.get("name"))
        w = c.get("coverage", c.get("w"))
        colors.append(Color(from_hex(c["hex"]), name, bool(name), weight=float(w) if _is_num(w) else None))
        if len(colors) == COLOR_MAX:
            break
    if not colors:
        return None
    stops = []
    grads = raw.get("gradients")
    if isinstance(grads, list) and grads and isinstance(grads[0], dict) and isinstance(grads[0].get("stops"), list):
        for s in grads[0]["stops"][:STOP_MAX]:
            if isinstance(s, dict) and _is_num(s.get("pos")) and isinstance(s.get("hex"), str) and _HEX.match(s["hex"]):
                stops.append((min(1.0, max(0.0, float(s["pos"]))), from_hex(s["hex"])))
        stops.sort(key=lambda s: s[0])
    pal = Palette(clean_text(raw.get("name"), TITLE_MAX) or "Palette", colors, stops if len(stops) > 1 else [])
    pal.auto_names()
    return pal


def parse(text):
    """Text of a .cdrop / .json file -> list of Palette (a library file holds several)."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise CdropError("Not a valid Chromadrop file")
    items = data["palettes"] if isinstance(data, dict) and isinstance(data.get("palettes"), list) else [data]
    out = [p for p in (_clean_palette(i) for i in items) if p]
    if not out:
        raise CdropError("No palette found in that file")
    return out


def load(path):
    with open(path, "rb") as f:
        raw = f.read(FILE_MAX + 1)
    if len(raw) > FILE_MAX:
        raise CdropError("That file is too big to be a palette")
    try:
        return parse(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise CdropError("Not a valid Chromadrop file")


def dump(pal, generator):
    r6 = lambda vals: [round(v, 6) for v in vals]
    name = clean_text(pal.name, TITLE_MAX) or "Palette"
    out = {"type": "chromadrop-palette", "version": 1, "name": name, "generator": generator,
           "colors": [{"name": clean_text(c.name), "hex": c.hex, "rgb": list(c.rgb), "srgb": r6(srgb01(c.rgb)),
                       "linear": r6(linear(c.rgb)), "acescg": r6(acescg(c.rgb)), "source": "auto" if c.auto else "pin",
                       "coverage": round(c.weight, 4) if c.weight is not None else None} for c in pal.colors]}
    if len(pal.stops) > 1:
        out["gradients"] = [{"name": name, "stops": [{"pos": round(p, 4), "hex": to_hex(c)} for p, c in pal.stops]}]
    return json.dumps(out, indent=2, ensure_ascii=False)


def save(path, pal, generator):
    with open(path, "wb") as f:
        f.write(dump(pal, generator).encode("utf-8"))


# ---------------------------------------------------------------- image sampling
def scene_name(pal):
    """Name of everything a card adds to a scene: object, material and texture file."""
    return "Cdrop_" + ((clean_text(pal.name, TITLE_MAX).strip(". ") or "Palette").replace(" ", "_"))


def store(folder, name, ext, data):
    """Write bytes to folder/name.ext and return the path. Never replaces a different file: adds _2, _3..."""
    for i in range(1, 1000):
        path = os.path.join(folder, "%s%s%s" % (name, "" if i == 1 else "_%d" % i, ext))
        if os.path.exists(path):
            with open(path, "rb") as f:
                if f.read() == data:
                    return path
            continue
        with open(path, "wb") as f:
            f.write(data)
        return path
    raise IOError("Too many files named " + name)


def sample(img, u, v, radius=1):
    """Average color around (u, v), in linear light."""
    w, h, px = img
    cx, cy = min(w - 1, max(0, int(u * w))), min(h - 1, max(0, int(v * h)))
    r = g = b = 0.0
    n = 0
    for y in range(max(0, cy - radius), min(h, cy + radius + 1)):
        for x in range(max(0, cx - radius), min(w, cx + radius + 1)):
            i = (y * w + x) * 4
            if px[i + 3] < 8:
                continue
            r += S2L[px[i]]
            g += S2L[px[i + 1]]
            b += S2L[px[i + 2]]
            n += 1
    return from_linear((r / n, g / n, b / n)) if n else (0, 0, 0)


def _mix(a, b, t, linear_light):
    if linear_light:
        A, B = linear(a), linear(b)
        return from_linear([A[k] + (B[k] - A[k]) * t for k in range(3)])
    return [int(round(a[k] + (b[k] - a[k]) * t)) for k in range(3)]


def fit_gradient(line, tolerance, linear_light=False):
    """
    Fewest stops that follow a list of colors: keep adding the point the gradient misses the most.
    linear_light: the ramp that will show the stops blends in linear (Blender, Houdini).
    """
    labs = [oklab(c) for c in line]
    idx = [0, len(line) - 1]
    while len(idx) < STOP_MAX:
        worst, at = tolerance, -1
        for i0, i1 in zip(idx, idx[1:]):
            A, B = line[i0], line[i1]
            for i in range(i0 + 1, i1):
                d = math.sqrt(dist2(oklab(_mix(A, B, (i - i0) / float(i1 - i0), linear_light)), labs[i]))
                if d > worst:
                    worst, at = d, i
        if at < 0:
            break
        idx.append(at)
        idx.sort()
    return [(round(i / float(len(line) - 1), 4), line[i]) for i in idx]


def linear_stops(stops, steps=65):
    """Same look for ramps that blend in linear: a few extra stops where the two blends differ."""
    if len(stops) < 2:
        return list(stops)
    line = [gradient_at(stops, i / float(steps - 1)) for i in range(steps)]
    return fit_gradient(line, 0.02, True)


def line_gradient(img, a, b, detail=45, radius=1, steps=129):
    """a, b: (u, v) ends of the line. detail 1-100, same scale as the web app."""
    pts = [i / float(steps - 1) for i in range(steps)]
    line = [sample(img, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, radius) for t in pts]
    return fit_gradient(line, 0.16 * 0.05 ** (detail / 100.0))


def extract(img, count=8, similar=12.0, min_pct=2.0, snap=True, keep=()):
    """Dominant colors (weighted k-means in CIELAB). keep: colors the user placed, never duplicated."""
    w, h, px = img
    step = max(1, int(math.ceil(max(w, h) / 200.0)))
    hist = {}
    total = 0
    for y in range(step // 2, h, step):
        for x in range(step // 2, w, step):
            i = (y * w + x) * 4
            if px[i + 3] < 128:
                continue
            r, g, b = px[i], px[i + 1], px[i + 2]
            key = (r >> 3, g >> 3, b >> 3)
            e = hist.get(key)
            if e is None:
                hist[key] = [1, r, g, b, x, y]
            else:
                e[0] += 1
                e[1] += r
                e[2] += g
                e[3] += b
            total += 1
    if not total:
        return []
    bins = sorted(hist.values(), key=lambda e: -e[0])
    # photos can have thousands of tiny bins: the heaviest 1500 carry the picture
    bins = [(e[0], (e[1] / float(e[0]), e[2] / float(e[0]), e[3] / float(e[0]))) for e in bins[:1500]]
    labs = [lab(*c) for _, c in bins]
    k = min(count, len(bins))
    centers = [labs[0]]
    dmin = [dist2(l, centers[0]) for l in labs]
    while len(centers) < k:
        i = max(range(len(bins)), key=lambda j: bins[j][0] * dmin[j])
        if dmin[i] <= 0:
            break
        centers.append(labs[i])
        dmin = [min(d, dist2(l, labs[i])) for d, l in zip(dmin, labs)]
    owner = [-1] * len(bins)
    for _ in range(14):
        moved = False
        acc = [[0.0, 0.0, 0.0, 0.0] for _ in centers]
        for i, l in enumerate(labs):
            o = min(range(len(centers)), key=lambda c: dist2(l, centers[c]))
            if o != owner[i]:
                owner[i], moved = o, True
            a, n = acc[o], bins[i][0]
            a[0] += l[0] * n
            a[1] += l[1] * n
            a[2] += l[2] * n
            a[3] += n
        centers = [(a[0] / a[3], a[1] / a[3], a[2] / a[3]) if a[3] else c for a, c in zip(acc, centers)]
        if not moved:
            break
    groups = []
    for c in range(len(centers)):
        mine = [bins[i] for i in range(len(bins)) if owner[i] == c]
        if not mine:
            continue
        n = float(sum(m[0] for m in mine))
        if snap:
            rgb = tuple(int(round(v)) for v in max(mine, key=lambda m: m[0])[1])
        else:
            rgb = from_linear([sum(s2l(m[1][j]) * m[0] for m in mine) / n for j in range(3)])
        groups.append([n, rgb, lab(*rgb)])
    groups.sort(key=lambda g: -g[0])
    merged = []
    for g in groups:
        hit = next((m for m in merged if math.sqrt(dist2(m[2], g[2])) < max(similar, 2)), None)
        if hit:
            hit[0] += g[0]
        else:
            merged.append(g)
    kept = [lab(*rgb) for rgb in keep]
    final = [g for g in merged if g[0] * 100.0 / total >= min_pct
             and all(math.sqrt(dist2(g[2], l)) >= max(similar, 2) for l in kept)]
    out = []
    for n, rgb, l in final:
        u, v = _place(img, l)
        out.append(Color(rgb, auto=True, weight=n / total, u=u, v=v))
    return out


def _place(img, target):
    """A spot well inside an area of this color, for the pin."""
    w, h, px = img
    G = 40
    ok = []
    for gy in range(G):
        for gx in range(G):
            i = (min(h - 1, int((gy + .5) * h / G)) * w + min(w - 1, int((gx + .5) * w / G))) * 4
            ok.append(dist2(lab(px[i], px[i + 1], px[i + 2]), target) if px[i + 3] >= 128 else False)
    best, spot = 1e18, (0.5, 0.5)
    for gy in range(G):
        for gx in range(G):
            here = ok[gy * G + gx]
            if here is False:
                continue
            d = here * 12.0      # the spot itself matters most, then its neighbors
            for y, x in ((gy - 1, gx), (gy + 1, gx), (gy, gx - 1), (gy, gx + 1)):
                e = ok[y * G + x] if 0 <= y < G and 0 <= x < G else 900.0
                d += 900.0 if e is False else min(e, 900.0)
            if d < best:
                best, spot = d, ((gx + .5) / G, (gy + .5) / G)
    return spot


# ---------------------------------------------------------------- card (host-independent draw list)
def card(pal, img_size=None, dark=True, footer=True):
    """
    Returns (width, height, ops). The host paints the ops in order:
      ("rect", x, y, w, h, rgb)
      ("image", x, y, w, h)
      ("gradient", x, y, w, h, stops)
      ("text", x, y_top, size, text, rgb, bold, right_aligned)
    """
    W, pad = 1600, 60
    bg, fg, fg2 = ((20, 21, 24), (236, 233, 227), (139, 143, 150)) if dark else ((244, 241, 234), (28, 28, 28), (107, 106, 102))
    ops, y, n = [], pad, len(pal.colors)
    ops.append(("text", pad, y, 44, clean_text(pal.name, TITLE_MAX) or "Palette", fg, True, False))
    y += 74
    if img_size:
        iw, ih = img_size
        s = min((W - 2 * pad) / float(iw), 760 / float(ih))
        ops.append(("image", int((W - iw * s) / 2), y, int(iw * s), int(ih * s)))
        y += int(ih * s) + 28
    cols = n if n <= 7 else min(7, int(math.ceil(n / math.ceil(n / 7.0))))
    gap, sh = 14, 190
    cw = (W - 2 * pad - gap * (max(cols, 1) - 1)) / float(max(cols, 1))
    for i, c in enumerate(pal.colors):
        x, top = int(pad + (i % cols) * (cw + gap)), y + (i // cols) * (sh + 104)
        ops.append(("rect", x, top, int(cw), sh, c.rgb))
        ops.append(("text", x, top + sh + 10, 22, clean_text(c.name)[:18], fg, True, False))
        ops.append(("text", x, top + sh + 38, 20, c.hex, fg, False, False))
        ops.append(("text", x, top + sh + 64, 17, "%d %d %d" % c.rgb, fg2, False, False))
    y += int(math.ceil(n / float(max(cols, 1)))) * (sh + 104)
    if len(pal.stops) > 1:
        ops.append(("gradient", pad, y + 6, W - 2 * pad, 70, pal.stops))
        y += 104
    if footer:
        ops.append(("text", pad, y + 8, 18, "%d color%s" % (n, "" if n == 1 else "s"), fg2, False, False))
        ops.append(("text", W - pad, y + 8, 18, "Chromadrop", fg2, False, True))
        y += 34
    H = int(y + pad - 10)
    return W, H, [("rect", 0, 0, W, H, bg)] + ops


def gradient_at(stops, t):
    if t <= stops[0][0]:
        return stops[0][1]
    for (p0, a), (p1, b) in zip(stops, stops[1:]):
        if t <= p1:
            k = (t - p0) / (p1 - p0) if p1 > p0 else 1.0
            return tuple(int(round(a[i] + (b[i] - a[i]) * k)) for i in range(3))
    return stops[-1][1]
