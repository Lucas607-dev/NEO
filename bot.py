
import os
import re

import discord
from discord.ext import commands
from dotenv import load_dotenv

from config import GUILD_ID, CHANNELS
from utils.storage import load_db, save_db


# ==========================================================
# CONFIGURATION
# ==========================================================

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    raise RuntimeError(
        "Token Discord introuvable. Vérifie ton fichier .env "
        "ou les variables d'environnement de l'hébergement."
    )

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.message_content = False


# ==========================================================
# ABRÉVIATIONS DES GRADES
# ==========================================================

GRADE_ABBREVIATIONS = {
    "Directeur Général de la Police Nationale": "D.G.P.N",
    "Directeur Général Adjoint": "D.G.A",
    "Directeur de l'ADSP": "D.ADSP",
    "Commissaire Général": "C.G",
    "Commissaire Principal": "C.P",
    "Commissaire Divisionnaire": "C.D",
    "Commissaire de Police": "C",
    "Commandant Divisionnaire Fonctionnel": "C.D.F",
    "Commandant Divisionnaire": "C.D",
    "Commandant de Police": "C",
    "Capitaine de Police": "CAP",
    "Lieutenant de Police": "L.T",
    "Major de Police": "M.J",
    "Brigadier-Chef de Police": "B.C",
    "Brigadier de Police": "B",
    "Gardien de la Paix": "G.P",
    "Élève Gardien de la Paix": "E.G.P",
}


def get_grade_abbreviation(grade):
    grade = str(grade or "Agent").strip()

    return GRADE_ABBREVIATIONS.get(
        grade,
        grade[:12].upper()
    )


def build_agent_nickname(profile):
    grade = get_grade_abbreviation(
        profile.get("grade", "Agent")
    )

    matricule = str(
        profile.get("matricule", "PN-00")
    )

    rp_name = str(
        profile.get("rp_name", "Agent")
    )

    prefix = f"[{grade}-{matricule}] "
    available = max(1, 32 - len(prefix))

    return prefix + rp_name[:available]


# ==========================================================
# BOT PRINCIPAL
# ==========================================================

class PoliceBot(commands.Bot):

    def __init__(self):
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None
        )

        self.db = load_db()

        self.db.setdefault("agent_profiles", {})
        self.db.setdefault("matricules", {})
        self.db.setdefault("settings", {})
        self.db.setdefault("mandates", {})
        self.db.setdefault("absences", {})

    async def update_matricule_registry(self):
        """
        Actualise le registre officiel des matricules.
        Renvoie True si la mise à jour a réussi.
        """
        return await update_matricule_registry(self)

    async def setup_hook(self):

        extensions = [
            "cogs.general",
            "cogs.personnel",
            "cogs.sanctions",
            "cogs.absences",
            "cogs.communication",
            "cogs.administration",
            "cogs.mandates",
            "cogs.agent_profiles",
            "cogs.tools",
        ]

        print("-----------------------------------")
        print("[DÉMARRAGE] Chargement des modules")
        print("-----------------------------------")

        for extension in extensions:
            try:
                await self.load_extension(extension)
                print(f"[OK] {extension} chargé")

            except Exception as error:
                print(
                    f"[ERREUR] Chargement de {extension} : {error!r}"
                )
                raise

        guild = discord.Object(id=GUILD_ID)

        self.tree.copy_global_to(guild=guild)

        try:
            synced = await self.tree.sync(guild=guild)

            print("-----------------------------------")
            print(
                f"[SLASH] {len(synced)} commande(s) synchronisée(s)."
            )
            print("-----------------------------------")

        except discord.HTTPException as error:
            print(
                f"[SLASH] Erreur de synchronisation : {error!r}"
            )
            raise


bot = PoliceBot()


# ==========================================================
# REGISTRE OFFICIEL DES MATRICULES
# ==========================================================

async def update_matricule_registry(client):

    channel_id = CHANNELS.get("matricules")

    if not channel_id:
        print(
            "[REGISTRE] ID du salon matricules absent de config.py."
        )
        return False

    channel = client.get_channel(int(channel_id))

    if channel is None:
        try:
            channel = await client.fetch_channel(int(channel_id))

        except (discord.HTTPException, discord.Forbidden) as error:
            print(
                f"[REGISTRE] Salon inaccessible : {error!r}"
            )
            return False

    if not isinstance(channel, discord.TextChannel):
        print(
            "[REGISTRE] Le salon configuré n'est pas textuel."
        )
        return False

    profiles = client.db.setdefault("agent_profiles", {})
    legacy = client.db.setdefault("matricules", {})

    assigned = {}

    # ------------------------------------------------------
    # FICHES INDIVIDUELLES VALIDÉES
    # ------------------------------------------------------

    for user_id, profile in profiles.items():

        if not isinstance(profile, dict):
            continue

        status = str(
            profile.get("status", "")
        ).strip().lower()

        if status not in (
            "validé",
            "valide",
            "approved",
            "validée",
        ):
            continue

        matricule = str(
            profile.get("matricule", "")
        ).upper().replace(" ", "")

        match = re.fullmatch(
            r"PN-(\d{2,3})",
            matricule
        )

        if not match:
            continue

        number = int(match.group(1))

        if not 0 <= number <= 100:
            continue

        assigned[number] = {
            "user_id": str(
                profile.get("user_id") or user_id
            ),
            "grade": profile.get(
                "grade",
                "Grade non renseigné"
            ),
        }

    # ------------------------------------------------------
    # ANCIENNES ATTRIBUTIONS
    # ------------------------------------------------------

    for user_id, entry in legacy.items():

        if not isinstance(entry, dict):
            continue

        matricule = str(
            entry.get("matricule", "")
        ).upper().replace(" ", "")

        match = re.fullmatch(
            r"PN-(\d{2,3})",
            matricule
        )

        if not match:
            continue

        number = int(match.group(1))

        if not 0 <= number <= 100:
            continue

        # Une fiche validée est prioritaire.
        if number not in assigned:
            assigned[number] = {
                "user_id": str(user_id),
                "grade": "Fiche à compléter",
            }

    # ------------------------------------------------------
    # CONSTRUCTION DU REGISTRE
    # ------------------------------------------------------

    lines = []

    for number in range(101):

        matricule = f"PN-{number:02d}"
        entry = assigned.get(number)

        if entry:

            user_id = entry["user_id"]

            grade = discord.utils.escape_markdown(
                str(entry["grade"])
            )

            lines.append(
                f"**{matricule}** — <@{user_id}>\n"
                f"└ {grade}"
            )

        else:

            lines.append(
                f"**{matricule}** — *Disponible*"
            )

    # ------------------------------------------------------
    # EMBED
    # ------------------------------------------------------

    embed = discord.Embed(
        title="🇫🇷 REGISTRE OFFICIEL DES MATRICULES",
        description=(
            "Registre automatique des agents de la Police Nationale."
        ),
        color=discord.Color.dark_blue(),
        timestamp=discord.utils.utcnow()
    )

    for start in range(0, 101, 20):

        section = lines[start:start + 20]

        embed.add_field(
            name=(
                f"Matricules PN-{start:02d} "
                f"à PN-{min(start + 19, 100):02d}"
            ),
            value="\n".join(section),
            inline=False
        )

    embed.add_field(
        name="Agents enregistrés",
        value=f"**{len(assigned)} / 101**",
        inline=True
    )

    embed.add_field(
        name="Matricules disponibles",
        value=f"**{101 - len(assigned)} / 101**",
        inline=True
    )

    embed.set_footer(
        text="Police Nationale • Registre automatique"
    )

    # ------------------------------------------------------
    # MESSAGE UNIQUE
    # ------------------------------------------------------

    settings = client.db.setdefault("settings", {})

    message_id = settings.get(
        "matricule_registry_message_id"
    )

    registry_message = None

    if message_id:

        try:
            registry_message = await channel.fetch_message(
                int(message_id)
            )

        except discord.NotFound:
            registry_message = None

        except (discord.HTTPException, discord.Forbidden) as error:
            print(
                f"[REGISTRE] Lecture impossible : {error!r}"
            )
            return False

        except (ValueError, TypeError):
            registry_message = None

    try:

        if registry_message:

            await registry_message.edit(
                content=None,
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none()
            )

        else:

            registry_message = await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none()
            )

            settings["matricule_registry_message_id"] = (
                str(registry_message.id)
            )

        save_db(client.db)

        print("[REGISTRE] Embed actualisé.")

        return True

    except discord.Forbidden:

        print(
            "[REGISTRE] Permissions manquantes : "
            "voir le salon, envoyer et modifier les messages."
        )

        return False

    except discord.HTTPException as error:

        print(
            f"[REGISTRE] Erreur Discord : {error!r}"
        )

        return False


# ==========================================================
# DÉMARRAGE DU BOT
# ==========================================================

@bot.event
async def on_ready():

    print("-----------------------------------")
    print(f"Connecté : {bot.user} ({bot.user.id})")
    print("Mode : COMMANDES SLASH")
    print("Police Nationale Bot opérationnel.")
    print("-----------------------------------")

    success = await bot.update_matricule_registry()

    if success:
        print("[REGISTRE] Mise à jour réussie.")
    else:
        print("[REGISTRE] Mise à jour non effectuée.")


# ==========================================================
# SYNCHRONISATION DES PSEUDOS
# ==========================================================

@bot.event
async def on_member_update(before, after):

    if before.roles == after.roles:
        return

    profile = bot.db.setdefault(
        "agent_profiles",
        {}
    ).get(str(after.id))

    if not isinstance(profile, dict):
        return

    status = str(
        profile.get("status", "")
    ).strip().lower()

    if status not in (
        "validé",
        "valide",
        "approved",
        "validée",
    ):
        return

    desired_nickname = build_agent_nickname(profile)

    if after.nick == desired_nickname:
        return

    try:

        await after.edit(
            nick=desired_nickname,
            reason="Synchronisation du pseudo avec la fiche PN"
        )

    except discord.Forbidden:

        print(
            f"[PSEUDO] Impossible de modifier le pseudo de {after.id}."
        )

    except discord.HTTPException as error:

        print(
            f"[PSEUDO] Erreur : {error!r}"
        )


# ==========================================================
# ERREURS DES COMMANDES SLASH
# ==========================================================

@bot.tree.error
async def on_app_command_error(interaction, error):

    original = getattr(error, "original", error)

    print(
        f"[ERREUR SLASH] {original!r}"
    )

    message = (
        "❌ Une erreur est survenue pendant l'exécution "
        "de cette commande. Consulte les journaux du bot."
    )

    try:

        if interaction.response.is_done():

            await interaction.followup.send(
                message,
                ephemeral=True
            )

        else:

            await interaction.response.send_message(
                message,
                ephemeral=True
            )

    except discord.HTTPException:
        pass


# ==========================================================
# LANCEMENT
# ==========================================================

bot.run(TOKEN)
