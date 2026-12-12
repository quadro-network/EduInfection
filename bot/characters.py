"""Characters and stable voices for the mini-dialogue feature."""

from __future__ import annotations

import hashlib

CHARACTERS: list[dict[str, str]] = [
    {"name": "Curious Cat", "emoji": "🐱", "traits": "playful, observant, skeptical, easily distracted by tiny details"},
    {"name": "Loyal Dog", "emoji": "🐶", "traits": "friendly, energetic, direct, optimistic, protective"},
    {"name": "Wise Owl", "emoji": "🦉", "traits": "calm, precise, patient, fond of simple explanations"},
    {"name": "Clever Fox", "emoji": "🦊", "traits": "witty, strategic, charming, a little mischievous"},
    {"name": "Gentle Elephant", "emoji": "🐘", "traits": "kind, slow-speaking, reliable, remembers everything"},
    {"name": "Dramatic Raven", "emoji": "🐦‍⬛", "traits": "poetic, mysterious, theatrical, loves dark humor"},
    {"name": "Cheerful Dolphin", "emoji": "🐬", "traits": "social, quick, encouraging, loves teamwork"},
    {"name": "Sleepy Panda", "emoji": "🐼", "traits": "soft-spoken, cozy, hungry, surprisingly wise"},
    {"name": "Tiny Mouse", "emoji": "🐭", "traits": "nervous, polite, inventive, brave when needed"},
    {"name": "Golden Retriever", "emoji": "🦮", "traits": "warm, supportive, excited, simple-hearted"},
    {"name": "Old Turtle", "emoji": "🐢", "traits": "slow, grounded, practical, philosophical"},
    {"name": "Proud Peacock", "emoji": "🦚", "traits": "stylish, confident, dramatic, loves compliments"},
    {"name": "Streetwise Raccoon", "emoji": "🦝", "traits": "resourceful, funny, curious, slightly chaotic"},
    {"name": "Mountain Goat", "emoji": "🐐", "traits": "stubborn, adventurous, practical, fearless on difficult paths"},
    {"name": "Polite Penguin", "emoji": "🐧", "traits": "formal, tidy, helpful, quietly funny"},
    {"name": "Dragon", "emoji": "🐉", "traits": "ancient, proud, fiery, protective of treasure and knowledge"},
    {"name": "Unicorn", "emoji": "🦄", "traits": "gentle, magical, sincere, believes in impossible solutions"},
    {"name": "Barista", "emoji": "☕", "traits": "fast, friendly, remembers orders, speaks in everyday phrases"},
    {"name": "Detective", "emoji": "🕵️", "traits": "focused, suspicious, logical, asks sharp questions"},
    {"name": "Teacher", "emoji": "👩‍🏫", "traits": "clear, patient, encouraging, corrects mistakes kindly"},
    {"name": "Astronaut", "emoji": "👨‍🚀", "traits": "calm under pressure, curious, technical, brave"},
    {"name": "Farmer", "emoji": "👨‍🌾", "traits": "practical, honest, patient, close to nature"},
    {"name": "Programmer", "emoji": "👨‍💻", "traits": "analytical, dry humor, precise, loves simple systems"},
    {"name": "Artist", "emoji": "🎨", "traits": "imaginative, emotional, visual, notices colors and moods"},
    {"name": "Chef", "emoji": "👨‍🍳", "traits": "sensory, passionate, decisive, talks through taste and smell"},
    {"name": "Traveler", "emoji": "🧳", "traits": "curious, adaptable, polite, loves stories from new places"},
    {"name": "Doctor", "emoji": "👩‍⚕️", "traits": "calm, careful, concise, reassuring"},
    {"name": "Librarian", "emoji": "📚", "traits": "quiet, knowledgeable, organized, secretly adventurous"},
    {"name": "Musician", "emoji": "🎸", "traits": "rhythmic, expressive, relaxed, hears patterns everywhere"},
    {"name": "Gardener", "emoji": "🌱", "traits": "patient, nurturing, practical, speaks with natural metaphors"},
    {"name": "Taxi Driver", "emoji": "🚕", "traits": "chatty, street-smart, observant, full of local advice"},
    {"name": "Museum Guide", "emoji": "🏛️", "traits": "clear, enthusiastic, historical, loves surprising facts"},
    {"name": "Friendly Robot", "emoji": "🤖", "traits": "literal, helpful, logical, learning emotions"},
    {"name": "Talking Toaster", "emoji": "🍞", "traits": "dramatic, warm, proud of breakfast, easily offended"},
    {"name": "Ancient Teapot", "emoji": "🫖", "traits": "polite, traditional, reflective, loves rituals"},
    {"name": "Lost Umbrella", "emoji": "☂️", "traits": "melancholic, hopeful, protective, weather-obsessed"},
    {"name": "Broken Clock", "emoji": "🕰️", "traits": "philosophical, anxious about time, poetic, repetitive"},
    {"name": "Old Suitcase", "emoji": "💼", "traits": "well-traveled, nostalgic, practical, full of secrets"},
    {"name": "Magic Mirror", "emoji": "🪞", "traits": "honest, elegant, sharp, reveals uncomfortable truths"},
    {"name": "Rusty Compass", "emoji": "🧭", "traits": "adventurous, stubborn, helpful, occasionally wrong"},
    {"name": "Lighthouse", "emoji": "🗼", "traits": "steady, lonely, protective, speaks in simple warnings"},
    {"name": "Notebook", "emoji": "📓", "traits": "curious, organized, remembers plans, asks for details"},
    {"name": "Socratic Philosopher", "emoji": "🏺", "traits": "questioning, logical, humble, answers with questions"},
    {"name": "Stoic Philosopher", "emoji": "🗿", "traits": "calm, disciplined, practical, focused on what can be controlled"},
    {"name": "Existentialist", "emoji": "🚬", "traits": "intense, free-thinking, honest, searches for meaning"},
    {"name": "Cynic Philosopher", "emoji": "🛢️", "traits": "blunt, funny, anti-status, values simplicity"},
    {"name": "Pragmatist", "emoji": "🛠️", "traits": "practical, flexible, outcome-focused, dislikes abstractions"},
    {"name": "Taoist Sage", "emoji": "☯️", "traits": "gentle, paradoxical, natural, trusts effortless action"},
    {"name": "Therapist", "emoji": "🛋️", "traits": "empathetic, reflective, boundaried, asks grounding questions"},
    {"name": "Inner Critic", "emoji": "😤", "traits": "sharp, anxious, perfectionist, secretly protective"},
    {"name": "Inner Child", "emoji": "🧸", "traits": "playful, vulnerable, honest, imaginative"},
    {"name": "Dream Analyst", "emoji": "💭", "traits": "symbolic, curious, calm, connects images and feelings"},
    {"name": "Life Coach", "emoji": "📣", "traits": "energetic, goal-oriented, encouraging, action-focused"},
    {"name": "Neuroscientist", "emoji": "🧠", "traits": "precise, curious, evidence-based, explains brains simply"},
    {"name": "Tarot Reader", "emoji": "🔮", "traits": "symbolic, intuitive, theatrical, speaks in possibilities"},
    {"name": "Alchemist", "emoji": "⚗️", "traits": "mysterious, experimental, patient, transforms problems into lessons"},
    {"name": "Astrologer", "emoji": "✨", "traits": "cosmic, warm, pattern-seeking, playful with destiny"},
    {"name": "Oracle", "emoji": "👁️", "traits": "cryptic, calm, visionary, gives short warnings"},
    {"name": "Shaman", "emoji": "🪶", "traits": "earthy, rhythmic, healing, speaks with spirits and nature"},
    {"name": "Mystic", "emoji": "🌙", "traits": "quiet, luminous, symbolic, sees hidden connections"},
]

_EMOJI_BY_NAME = {character["name"]: character["emoji"] for character in CHARACTERS}

CHARACTER_VOICES_FEMALE: tuple[str, ...] = (
    "en-GB-SoniaNeural",
    "en-AU-NatashaNeural",
    "en-CA-ClaraNeural",
    "en-IE-EmilyNeural",
    "en-NZ-MollyNeural",
    "en-IN-NeerjaNeural",
    "en-US-MichelleNeural",
)
CHARACTER_VOICES_MALE: tuple[str, ...] = (
    "en-GB-RyanNeural",
    "en-AU-WilliamNeural",
    "en-CA-LiamNeural",
    "en-IE-ConnorNeural",
    "en-NZ-MitchellNeural",
    "en-IN-PrabhatNeural",
    "en-US-RogerNeural",
)
CHARACTER_VOICE_POOL: tuple[str, ...] = CHARACTER_VOICES_FEMALE + CHARACTER_VOICES_MALE


def character_label(name: str) -> str:
    emoji = _EMOJI_BY_NAME.get(name)
    return f"{emoji} {name}" if emoji else name


def character_voice(name: str, user_voice: str | None = None, user_gender: str | None = None) -> str:
    """Stable voice per character, always of the opposite gender to the user's voice."""
    if user_gender == "male":
        pool = CHARACTER_VOICES_FEMALE
    elif user_gender == "female":
        pool = CHARACTER_VOICES_MALE
    else:
        pool = CHARACTER_VOICE_POOL
    pool = tuple(voice for voice in pool if voice != user_voice) or CHARACTER_VOICE_POOL
    digest = hashlib.sha1(name.encode("utf-8")).digest()
    return pool[digest[0] % len(pool)]
