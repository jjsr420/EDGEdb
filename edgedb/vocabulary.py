"""Human labels for catalog results. Descriptions classify formats, never runtime behavior."""
import re

EXAMPLES = {
    "depot:16981794023684367237": "Vendor character template",
    "depot:6983223067121973451": "Vendor appearance options",
    "depot:5562996267941259776": "SMG combat animations",
    "depot:9562379042030747676": "Mantis blade facial animation",
    "depot:15310493020661802135": "Blunt finisher facial animation",
}

_EXAMPLE_SUFFIX = {
    "depot:16981794023684367237": "ent",
    "depot:6983223067121973451": "app",
    "depot:5562996267941259776": "anims",
    "depot:9562379042030747676": "anims",
    "depot:15310493020661802135": "anims",
}

# The catalog keeps the original spelling, ID and evidence alongside these labels.
# Each value describes a class of file, even for a named reference with no provider.
_FORMATS = {
    # Characters, objects, animation and behavior
    "ent": ("Entity template", "Defines the parts and settings of a character or object."),
    "app": ("Appearance options", "Groups visual parts into named looks for a character or object."),
    "mesh": ("3D model", "Describes the shape of a model and the materials on its surfaces."),
    "rig": ("Animation skeleton", "Defines the bones and joints that move a model."),
    "anims": ("Animation set", "Groups motion clips and their timed events."),
    "animgraph": ("Animation graph", "Describes how motions can be selected, blended and changed."),
    "cookedanims": ("Prepared animations", "Stores animation data prepared for the game."),
    "actionanimdb": ("Action animation table", "Connects actions to possible motions."),
    "genericanimdb": ("Animation table", "Organizes motion choices for animation systems."),
    "morphtarget": ("Shape variation", "Describes how a model changes from its original shape."),
    "facialsetup": ("Facial animation setup", "Defines controls for moving parts of a face."),
    "facialcustom": ("Face customization", "Describes settings for changing facial features."),
    "hp": ("Hair profile", "Describes the appearance of hair, including its coloring."),
    "garmentlayerparams": ("Clothing layers", "Sets rules for combining clothing on a body."),
    "charcustpreset": ("Character preset", "Groups appearance choices into a starting look."),
    "ccstate": ("Character creation settings", "Records a set of choices from character creation."),
    "workspot": ("Activity point", "Describes actions and motions for a character at a particular spot."),
    "community": ("Population group", "Organizes characters and their activity settings for an area."),
    "smartobject": ("Interactive object", "Describes how a character can use an object."),
    "smartobjects": ("Interactive object group", "Groups object interactions for an area of the world."),
    "aiarch": ("Behavior profile", "Defines a shared behavior setup for a type of actor."),
    "archetypes": ("Behavior profiles", "Groups shared actor behavior setups."),
    "behavior": ("Behavior rules", "Describes how an actor can choose between actions."),
    "interaction": ("Interaction settings", "Defines possible actions involving a character or object."),
    "hitrepresentation": ("Hit zones", "Describes the parts of an object or character that can receive hits."),
    "effect": ("Effect", "Groups the parts of an effect such as a trail or a burst of light."),
    "es": ("Gameplay effect", "Describes a gameplay effect and the actions associated with it."),
    "particle": ("Particle effect", "Defines the behavior of small visual elements such as sparks or smoke."),
    # Surfaces and lighting
    "xbm": ("Texture", "Stores image data such as surface color or fine detail."),
    "dtex": ("Dynamic texture", "Defines an image surface whose contents can change."),
    "texarray": ("Texture collection", "Groups several texture images into one resource."),
    "cubemap": ("Surrounding view", "Stores directional images of the surroundings for effects such as reflections."),
    "mi": ("Material settings", "Sets the textures and surface properties for a material."),
    "mt": ("Material template", "Defines the available controls for a family of materials."),
    "remt": ("Surface template", "Defines shared settings for rendering a type of surface."),
    "matlib": ("Material library", "Organizes reusable materials."),
    "mlsetup": ("Layered material", "Combines surface layers and sets the appearance of each one."),
    "cooked_mlsetup": ("Prepared material layers", "Stores layered material settings prepared for the game."),
    "mlmask": ("Material mask", "Maps where individual material layers appear on a surface."),
    "mltemplate": ("Material layer template", "Describes a reusable surface layer such as fabric or metal."),
    "gradient": ("Color gradient", "Defines a transition between colors."),
    "regionset": ("Surface regions", "Groups areas of a model for separate material settings."),
    "ies": ("Light distribution", "Describes how bright a light is in different directions."),
    "gidata": ("Indirect lighting", "Stores lighting information for light reflected around an area."),
    "envprobe": ("Environment sample", "Captures surroundings for local reflections or lighting."),
    "env": ("Environment setup", "Groups settings for the look of the environment, such as weather and lighting."),
    "envparam": ("Environment settings", "Stores individual settings for the appearance of the surroundings."),
    "lights": ("World lights", "Collects light information for an area of the world."),
    # World and vehicles
    "streamingsector": ("World sector", "Groups world objects into a section that can load separately."),
    "streamingsector_inplace": ("World sector data", "Stores prepared data associated with a section of the world."),
    "streamingworld": ("World layout", "Organizes the sections of a world that can load independently."),
    "streamingblock": ("World block", "Groups sections of the world for loading."),
    "streamingquerydata": ("World lookup data", "Helps locate world data for loading."),
    "cookedprefab": ("Prepared object group", "Stores a group of objects prepared for placement in the world."),
    "terrainsetup": ("Terrain settings", "Describes the setup of ground surfaces."),
    "cfoliage": ("Vegetation", "Stores prepared vegetation for an area of the world."),
    "fp": ("Plant profile", "Defines shared settings for a type of vegetation."),
    "folbrush": ("Vegetation brush", "Groups settings for placing vegetation across an area."),
    "foldest": ("Vegetation damage", "Describes how vegetation can break under physical forces."),
    "fb2tl": ("Vegetation mapping", "Relates vegetation placement to terrain layers."),
    "phys": ("Physics model", "Describes physical shapes and collision properties."),
    "physicalscene": ("Physics scene", "Groups physical objects and their simulation settings."),
    "physmatlib": ("Physical materials", "Organizes physical surface properties such as friction."),
    "geometry_cache": ("Collision geometry", "Stores precomputed shapes for collision checks."),
    "acousticdata": ("Area acoustics", "Describes the way an environment affects sound."),
    "locopaths": ("Movement paths", "Records possible paths through a world."),
    "areas": ("World areas", "Describes named or bounded parts of a world."),
    "location": ("Location data", "Organizes location information for a world."),
    "devices": ("World devices", "Collects information about devices in a world."),
    "loot": ("Loot data", "Collects information about items available to obtain in a world."),
    "cminimap": ("Minimap section", "Stores part of the small map displayed during play."),
    "mappins": ("Map markers", "Describes markers for locations on the map."),
    "poimappins": ("Points of interest", "Groups map markers for places of interest."),
    "traffic_collisions": ("Traffic collisions", "Stores information for checking collisions in traffic."),
    "traffic_persistent": ("Traffic data", "Records shared traffic information for a world."),
    "lane_spots": ("Lane points", "Marks positions along traffic lanes."),
    "lane_polygons": ("Lane shapes", "Describes the areas occupied by traffic lanes."),
    "lane_connections": ("Lane connections", "Records how traffic lanes join one another."),
    "null_areas": ("Traffic exclusions", "Describes areas excluded from traffic data."),
    "spatial_representation": ("Traffic layout", "Organizes the positions of traffic features."),
    "curveset": ("Value curves", "Defines how one value changes as another increases or decreases."),
    "curveresset": ("Curve collection", "Groups related sets of value curves."),
    "camcurveset": ("Camera curves", "Describes how camera settings vary with an input."),
    "vehcurveset": ("Vehicle curves", "Describes how vehicle settings vary with an input."),
    "vehcommoncurveset": ("Shared vehicle curves", "Collects value curves shared between vehicle setups."),
    "bikecurveset": ("Motorcycle curves", "Describes how motorcycle settings vary with an input."),
    "audiovehcurveset": ("Audio curves", "Describes how sound settings vary with an input."),
    # Story, sound and text
    "quest": ("Quest", "Organizes the steps and branches of a quest."),
    "questphase": ("Quest phase", "Describes a section of a quest and its possible transitions."),
    "gamedef": ("Game definition", "Groups settings and resources for a game or activity."),
    "game": ("Game setup", "Describes a starting setup for game content."),
    "scene": ("Story scene", "Organizes dialogue, choices and timed actions in a scene."),
    "scenerid": ("Scene animation data", "Holds motion information associated with a scene."),
    "scenesversions": ("Scene versions", "Tracks versions of scene resources."),
    "conversations": ("Conversation group", "Organizes related conversations."),
    "journal": ("Journal", "Organizes journal entries such as descriptions of quests."),
    "journaldesc": ("Journal description", "Describes the structure of journal information."),
    "wem": ("Audio clip", "Stores recorded audio such as dialogue, music or a sound effect."),
    "bnk": ("Sound bank", "Groups audio data and settings for playing sounds."),
    "opuspak": ("Audio package", "Collects compressed sound clips in a single file."),
    "opusinfo": ("Audio index", "Helps locate clips inside compressed audio packages."),
    "audio_metadata": ("Sound information", "Describes audio resources and their identifying details."),
    "voicetags": ("Voice labels", "Lists identifiers for character voices."),
    "lipmap": ("Lip movement mapping", "Associates speech information with mouth movements."),
    "bk2": ("Video clip", "Stores a prerecorded video sequence."),
    # Interface
    "inkwidget": ("Interface element", "Describes a reusable group of on-screen controls or graphics."),
    "inkatlas": ("Interface images", "Organizes small images such as icons within a shared texture."),
    "inkanim": ("Interface animation", "Describes how interface elements change over time."),
    "inkstyle": ("Interface style", "Defines shared visual settings for interface elements."),
    "inkfontfamily": ("Font family", "Groups related fonts and their styles."),
    "inktypography": ("Text styles", "Groups settings for displaying text."),
    "fnt": ("Font", "Describes the appearance of letters and symbols."),
    "inkhud": ("Heads-up display", "Organizes information shown over the game view."),
    "inkmenu": ("Menu", "Defines the structure of an interface menu."),
    "inklayers": ("Interface layers", "Organizes interface elements into display layers."),
    "inkshapecollection": ("Interface shapes", "Groups reusable shapes for on-screen graphics."),
    "inkfullscreencomposition": ("Full-screen layout", "Describes how interface content fills the screen."),
    "inkcharcustomization": ("Character creation interface", "Organizes choices in the character creation interface."),
    "inkenginesettings": ("Interface engine settings", "Defines shared controls for the interface system."),
    "inkgamesettings": ("Game interface settings", "Groups interface settings specific to the game."),
    "credits": ("Credits", "Organizes names and roles for the credits."),
    "chromaset": ("Device lighting", "Maps lighting patterns to supported external devices."),
    # General data
    "json": ("Structured data", "Organizes named values and lists, including text such as subtitles."),
    "csv": ("Data table", "Organizes values in rows and columns."),
    "reslist": ("Resource list", "Lists references to other resources."),
    "dlc_manifest": ("Additional content list", "Describes the contents of an add-on package."),
    "dat": ("Data file", "Stores data whose structure depends on the system that reads it."),
}
for _other, _base in (("w2mesh", "mesh"), ("w2mi", "mi"), ("xcube", "cubemap")):
    _FORMATS[_other] = _FORMATS[_base]

_SYNTHETIC = {
    "event": ("Animation event", "Represents a timed request in the example animation."),
    "effect": ("Effect", "Represents a visual effect in the example."),
    "vehicle": ("Vehicle", "Demonstrates how a vehicle can have several paint options."),
    "material": ("Paint material", "Represents a paint choice for the example vehicle."),
    "texture": ("Texture", "Represents an image applied to the example paint."),
}

_ACRONYMS = frozenset(
    "ai ads ar bbs cc cd cpu dlc ep1 fps fx gi gpu gps gui hd hud id led lod "
    "npc pbr rgb rpg sfx smg tv ui uv vfx vo vr".split()
)
_SEPARATORS = re.compile(r"[_\s.]+|(?<=[a-zA-Z0-9])-(?=[a-zA-Z])")
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
_GENERATED = re.compile(r"(?:[a-f0-9]{16,}|-?\d+(?: -?\d+)*)$", re.IGNORECASE)
_AUDIO_ID = re.compile(r"(?<=\w)_[a-f0-9]{16}$", re.IGNORECASE)


def match_kind(words):
    """An exact type label such as '3D models' can also find files by suffix."""
    term = ' '.join(words).casefold()
    return [suffix for suffix, (kind, _) in _FORMATS.items()
            if term in (kind.casefold(), kind.casefold()+'s')]


def _title(stem: str, kind: str) -> str:
    """Expand word breaks without stripping signed coordinates or variant numbers."""
    words = _SEPARATORS.split(_CAMEL.sub(" ", stem).strip(" _."))
    text = " ".join(word.upper() if word.lower() in _ACRONYMS else word for word in words)
    if _GENERATED.fullmatch(text):
        return f"{kind} {text}"
    return text[:1].upper() + text[1:]


def describe(key: str, name: str | None) -> dict[str, str]:
    """Return a display label and its basis. The caller keeps the original key and name."""
    if key in EXAMPLES:
        kind, role = _FORMATS[_EXAMPLE_SUFFIX[key]]
        return dict(title=EXAMPLES[key], kind=kind, role=role, basis="known example")
    namespace = key.partition(":")[0]
    if namespace in _SYNTHETIC:
        kind, role = _SYNTHETIC[namespace]
        return dict(title=name or key, kind=kind, role=role, basis="synthetic example")
    if not name:
        return dict(title=key, kind="Unnamed resource",
                    role="The catalog has an identifier but no matching file name.", basis="unknown")

    filename = name.replace("\\", "/").rsplit("/", 1)[-1]
    stem, dot, suffix = filename.rpartition(".")
    known = _FORMATS.get(suffix.lower()) if dot else None
    if known:
        kind, role = known
        # Recorded dialogue frequently ends in a hexadecimal clip identifier.
        # Keep it in the full path and omit it from a descriptive display title.
        if suffix.lower() == "wem":
            stem = _AUDIO_ID.sub("", stem)
        return dict(title=_title(stem, kind) or filename, kind=kind, role=role, basis="file extension")
    title = _title(stem if dot else filename, "Resource")
    return dict(title=title or filename or key, kind="Unclassified resource",
                role="The file name does not establish what this resource does.", basis="unknown")
