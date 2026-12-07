
import re

import discord
from discord import app_commands
from discord.ext import commands

from config import CHANNELS, MANAGEMENT_ROLE_KEYS, GUILD_ID
from utils.storage import save_db
from utils.helpers import (
    get_authority_level,
    can_manage_target,
    has_any_role,
    is_super_admin,
)


# ==========================================================
# CONFIGURATION
# ==========================================================

MATRICULE_PATTERN = re.compile(
    r"^PN-(?:0[0-9]|[1-9][0-9]|100)$"
)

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


# ==========================================================
# PERMISSIONS
# ==========================================================

def can_manage_profiles(member):
    return (
        is_super_admin(member)
        or (
            get_authority_level(member) > 0
            and has_any_role(member, MANAGEMENT_ROLE_KEYS)
        )
    )


def can_manage_this_profile(actor, target):
    """
    Les super-admins peuvent gérer toutes les fiches,
    y compris leur propre fiche.

    Les autres responsables restent soumis à la hiérarchie.
    """
    if is_super_admin(actor):
        return True

    return can_manage_target(actor, target)


# ==========================================================
# PSEUDO OFFICIEL
# ==========================================================

def build_nickname(profile):
    grade = str(profile.get("grade", "Agent")).strip()

    abbreviation = GRADE_ABBREVIATIONS.get(
        grade,
        grade[:12].upper()
    )

    matricule = str(profile.get("matricule", "PN-00"))
    rp_name = str(profile.get("rp_name", "Agent"))

    prefix = f"[{abbreviation}-{matricule}] "
    available = max(1, 32 - len(prefix))

    return prefix + rp_name[:available]


# ==========================================================
# COG PRINCIPAL
# ==========================================================

class AgentProfiles(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

        self.bot.db.setdefault("agent_profiles", {})
        self.bot.db.setdefault("matricules", {})

    # ======================================================
    # VÉRIFICATION DU SERVEUR
    # ======================================================

    def is_correct_guild(self, interaction):
        return (
            interaction.guild is not None
            and interaction.guild.id == GUILD_ID
        )

    # ======================================================
    # REGISTRE DES MATRICULES
    # ======================================================

    async def update_registry(self):
        """
        Appelle la fonction de mise à jour exposée par bot.py.
        """

        if not hasattr(self.bot, "update_matricule_registry"):
            print(
                "[MATRICULES] Fonction update_matricule_registry "
                "non disponible sur le bot."
            )
            return False

        try:
            await self.bot.update_matricule_registry()
            return True

        except Exception as error:
            print(f"[MATRICULES] Erreur de mise à jour : {error!r}")
            return False

    def matricule_is_taken(
        self,
        matricule,
        excluded_user_id=None
    ):
        matricule = matricule.upper().replace(" ", "")

        profiles = self.bot.db.setdefault("agent_profiles", {})
        legacy = self.bot.db.setdefault("matricules", {})

        for user_id, profile in profiles.items():

            if str(user_id) == str(excluded_user_id):
                continue

            if not isinstance(profile, dict):
                continue

            existing = str(
                profile.get("matricule", "")
            ).upper().replace(" ", "")

            if (
                existing == matricule
                and profile.get("status") != "Refusée"
            ):
                return True

        for user_id, data in legacy.items():

            if str(user_id) == str(excluded_user_id):
                continue

            if not isinstance(data, dict):
                continue

            existing = str(
                data.get("matricule", "")
            ).upper().replace(" ", "")

            if existing == matricule:
                return True

        return False

    # ======================================================
    # SALON DES FICHES
    # ======================================================

    async def get_profile_channel(self):

        channel_id = CHANNELS.get("agent_profiles")

        if not channel_id:
            return None

        channel = self.bot.get_channel(channel_id)

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)

            except discord.HTTPException as error:
                print(f"[FICHES] Salon inaccessible : {error!r}")
                return None

        if isinstance(channel, discord.TextChannel):
            return channel

        return None

    # ======================================================
    # MODIFICATION DU PSEUDO
    # ======================================================

    async def rename_member(self, member, profile):

        nickname = build_nickname(profile)

        try:
            await member.edit(
                nick=nickname,
                reason="Fiche Police Nationale validée"
            )

            return True, nickname

        except discord.Forbidden:
            return (
                False,
                "Permissions de modification du pseudo insuffisantes."
            )

        except discord.HTTPException as error:
            print(f"[PSEUDO] Erreur : {error!r}")

            return (
                False,
                "Erreur Discord pendant le changement de pseudo."
            )

    # ======================================================
    # EMBED DE LA FICHE
    # ======================================================

    def create_profile_embed(self, member, profile):

        status = profile.get("status", "Non renseigné")

        if status == "Validée":
            color = discord.Color.green()

        elif status == "Refusée":
            color = discord.Color.red()

        else:
            color = discord.Color.orange()

        embed = discord.Embed(
            title="🇫🇷 Police Nationale — Fiche individuelle",
            color=color,
            timestamp=discord.utils.utcnow()
        )

        embed.add_field(
            name="Matricule",
            value=profile.get("matricule", "Non renseigné"),
            inline=True
        )

        embed.add_field(
            name="Grade",
            value=profile.get("grade", "Non renseigné"),
            inline=True
        )

        embed.add_field(
            name="Identité RP",
            value=profile.get("rp_name", "Non renseigné"),
            inline=False
        )

        embed.add_field(
            name="Roblox",
            value=profile.get("roblox", "Non renseigné"),
            inline=True
        )

        embed.add_field(
            name="Discord",
            value=member.mention,
            inline=True
        )

        embed.add_field(
            name="Pseudo officiel",
            value=build_nickname(profile),
            inline=False
        )

        embed.add_field(
            name="Statut",
            value=status,
            inline=False
        )

        if profile.get("refusal_reason"):
            embed.add_field(
                name="Motif du refus",
                value=profile["refusal_reason"][:1000],
                inline=False
            )

        if profile.get("validated_by"):
            embed.add_field(
                name="Validée par",
                value=f"<@{profile['validated_by']}>",
                inline=True
            )

        if profile.get("refused_by"):
            embed.add_field(
                name="Refusée par",
                value=f"<@{profile['refused_by']}>",
                inline=True
            )

        embed.set_thumbnail(
            url=member.display_avatar.url
        )

        embed.set_footer(
            text="Police Nationale • Gestion des fiches agents"
        )

        return embed

    # ======================================================
    # PUBLICATION / ACTUALISATION DE LA FICHE
    # ======================================================

    async def refresh_profile_message(self, member, profile):

        channel = await self.get_profile_channel()

        if channel is None:
            return False

        message_id = profile.get("profile_message_id")

        if message_id:

            try:
                message = await channel.fetch_message(
                    int(message_id)
                )

                await message.edit(
                    embed=self.create_profile_embed(
                        member,
                        profile
                    )
                )

                return True

            except discord.NotFound:
                pass

            except (discord.HTTPException, ValueError) as error:
                print(f"[FICHES] Modification impossible : {error!r}")
                return False

        try:
            message = await channel.send(
                embed=self.create_profile_embed(
                    member,
                    profile
                )
            )

            profile["profile_message_id"] = str(message.id)

            save_db(self.bot.db)

            return True

        except discord.HTTPException as error:
            print(f"[FICHES] Publication impossible : {error!r}")
            return False

    # ======================================================
    # OUTILS
    # ======================================================

    def get_target_profile(self, member):

        profiles = self.bot.db.setdefault(
            "agent_profiles",
            {}
        )

        profile = profiles.get(str(member.id))

        return profile if isinstance(profile, dict) else None

    async def check_manager(self, interaction, member):

        actor = interaction.user

        if not can_manage_profiles(actor):
            await interaction.followup.send(
                "⛔ Tu n'as pas l'autorisation de gérer les fiches.",
                ephemeral=True
            )
            return False

        if not can_manage_this_profile(actor, member):
            await interaction.followup.send(
                "⛔ Hiérarchie insuffisante : tu ne peux pas gérer "
                "la fiche d'un membre de grade égal ou supérieur au tien.",
                ephemeral=True
            )
            return False

        return True

    # ======================================================
    # /ORG
    # ======================================================

    @app_commands.command(
        name="org",
        description="Créer une fiche individuelle Police Nationale."
    )
    @app_commands.describe(
        matricule="Matricule entre PN-00 et PN-100",
        grade="Grade RP exact",
        nom_rp="Prénom et nom RP",
        roblox="Identifiant Roblox",
        membre="Membre concerné (toi-même par défaut)"
    )
    @app_commands.guild_only()
    async def org(
        self,
        interaction: discord.Interaction,
        matricule: str,
        grade: str,
        nom_rp: str,
        roblox: str,
        membre: discord.Member = None
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Cette commande doit être utilisée sur le serveur PN.",
                ephemeral=True
            )

        member = membre or interaction.user

        if member.bot:
            return await interaction.response.send_message(
                "⛔ Impossible de créer une fiche pour un bot.",
                ephemeral=True
            )

        own_profile = member.id == interaction.user.id

        if not own_profile:

            if not can_manage_profiles(interaction.user):
                return await interaction.response.send_message(
                    "⛔ Tu ne peux pas créer une fiche pour un autre agent.",
                    ephemeral=True
                )

            if not can_manage_this_profile(interaction.user, member):
                return await interaction.response.send_message(
                    "⛔ Tu ne peux pas créer une fiche pour un membre "
                    "de grade égal ou supérieur au tien.",
                    ephemeral=True
                )

        matricule = matricule.upper().replace(" ", "")

        if not MATRICULE_PATTERN.fullmatch(matricule):
            return await interaction.response.send_message(
                "❌ Matricule invalide. Format accepté : PN-00 à PN-100.",
                ephemeral=True
            )

        grade = grade.strip()
        nom_rp = nom_rp.strip()
        roblox = roblox.strip()

        if not grade or not nom_rp or not roblox:
            return await interaction.response.send_message(
                "❌ Tous les champs doivent être remplis.",
                ephemeral=True
            )

        profiles = self.bot.db.setdefault(
            "agent_profiles",
            {}
        )

        if str(member.id) in profiles:
            return await interaction.response.send_message(
                "⚠️ Une fiche existe déjà pour cet agent.",
                ephemeral=True
            )

        if self.matricule_is_taken(matricule):
            return await interaction.response.send_message(
                f"⛔ Le matricule **{matricule}** est déjà attribué ou réservé.",
                ephemeral=True
            )

        profile = {
            "user_id": str(member.id),
            "matricule": matricule,
            "grade": grade[:100],
            "rp_name": nom_rp[:100],
            "roblox": roblox[:100],
            "created_by": str(interaction.user.id),
            "created_at": discord.utils.utcnow().isoformat(),
            "status": "En attente de validation",
            "profile_message_id": None
        }

        profiles[str(member.id)] = profile

        save_db(self.bot.db)

        await interaction.response.defer(ephemeral=True)

        published = await self.refresh_profile_message(
            member,
            profile
        )

        result = (
            f"✅ Fiche créée pour {member.mention}.\n"
            f"**Matricule :** {matricule}\n"
            f"**Grade :** {grade}\n"
            "**Statut :** En attente de validation."
        )

        if not published:
            result += (
                "\n⚠️ La fiche est enregistrée, mais sa publication "
                "dans le salon des fiches a échoué."
            )

        result += (
            "\n\nUn responsable doit utiliser `/valider` "
            "pour accepter cette fiche."
        )

        await interaction.followup.send(
            result,
            ephemeral=True
        )

    # ======================================================
    # /VALIDER
    # ======================================================

    @app_commands.command(
        name="valider",
        description="Valider la fiche d'un agent."
    )
    @app_commands.describe(
        membre="Agent dont la fiche doit être validée"
    )
    @app_commands.guild_only()
    async def valider(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        if not await self.check_manager(interaction, membre):
            return

        profile = self.get_target_profile(membre)

        if profile is None:
            return await interaction.followup.send(
                "❌ Aucune fiche trouvée pour cet agent.",
                ephemeral=True
            )

        if profile.get("status") == "Validée":
            return await interaction.followup.send(
                "⚠️ Cette fiche est déjà validée.",
                ephemeral=True
            )

        if profile.get("status") == "Refusée":
            return await interaction.followup.send(
                "⛔ Cette fiche a été refusée. "
                "Une nouvelle fiche doit être créée.",
                ephemeral=True
            )

        matricule = str(
            profile.get("matricule", "")
        ).upper().replace(" ", "")

        if not MATRICULE_PATTERN.fullmatch(matricule):
            return await interaction.followup.send(
                "⛔ Le matricule enregistré est invalide. "
                "La fiche doit être corrigée avant validation.",
                ephemeral=True
            )

        if self.matricule_is_taken(
            matricule,
            excluded_user_id=membre.id
        ):
            return await interaction.followup.send(
                f"⛔ Le matricule **{matricule}** est déjà attribué "
                "à un autre agent.",
                ephemeral=True
            )

        profile["matricule"] = matricule
        profile["status"] = "Validée"
        profile["validated_by"] = str(interaction.user.id)
        profile["validated_at"] = discord.utils.utcnow().isoformat()

        profile.pop("refusal_reason", None)

        save_db(self.bot.db)

        renamed, rename_result = await self.rename_member(
            membre,
            profile
        )

        registry_updated = await self.update_registry()

        published = await self.refresh_profile_message(
            membre,
            profile
        )

        result = (
            f"✅ La fiche de {membre.mention} a été validée.\n"
            f"**Matricule :** {profile['matricule']}\n"
            f"**Pseudo officiel :** `{build_nickname(profile)}`"
        )

        if not renamed:
            result += f"\n⚠️ Pseudo non modifié : {rename_result}"

        if not published:
            result += (
                "\n⚠️ Impossible d'actualiser la fiche dans le salon."
            )

        if not registry_updated:
            result += (
                "\n⚠️ Le registre des matricules n'a pas pu "
                "être actualisé."
            )

        await interaction.followup.send(
            result,
            ephemeral=True
        )

    # ======================================================
    # /REFUSER
    # ======================================================

    @app_commands.command(
        name="refuser",
        description="Refuser la fiche d'un agent."
    )
    @app_commands.describe(
        membre="Agent concerné",
        motif="Motif du refus"
    )
    @app_commands.guild_only()
    async def refuser(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        motif: str
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        if not await self.check_manager(interaction, membre):
            return

        profile = self.get_target_profile(membre)

        if profile is None:
            return await interaction.followup.send(
                "❌ Aucune fiche trouvée pour cet agent.",
                ephemeral=True
            )

        if profile.get("status") == "Validée":
            return await interaction.followup.send(
                "⛔ Cette fiche est déjà validée. "
                "Contacte un responsable pour la corriger.",
                ephemeral=True
            )

        if profile.get("status") == "Refusée":
            return await interaction.followup.send(
                "⚠️ Cette fiche a déjà été refusée.",
                ephemeral=True
            )

        motif = motif.strip()

        if not motif:
            return await interaction.followup.send(
                "❌ Tu dois indiquer un motif de refus.",
                ephemeral=True
            )

        profile["status"] = "Refusée"
        profile["refusal_reason"] = motif[:1000]
        profile["refused_by"] = str(interaction.user.id)
        profile["refused_at"] = discord.utils.utcnow().isoformat()

        save_db(self.bot.db)

        registry_updated = await self.update_registry()

        published = await self.refresh_profile_message(
            membre,
            profile
        )

        result = (
            f"❌ La fiche de {membre.mention} a été refusée.\n"
            f"**Motif :** {profile['refusal_reason']}"
        )

        if not published:
            result += (
                "\n⚠️ Impossible d'actualiser la fiche dans le salon."
            )

        if not registry_updated:
            result += (
                "\n⚠️ Le registre des matricules n'a pas pu "
                "être actualisé."
            )

        await interaction.followup.send(
            result,
            ephemeral=True
        )

    # ======================================================
    # /INFO
    # ======================================================

    @app_commands.command(
        name="info",
        description="Consulter une fiche individuelle."
    )
    @app_commands.describe(
        membre="Membre concerné (toi-même par défaut)"
    )
    @app_commands.guild_only()
    async def info(
        self,
        interaction: discord.Interaction,
        membre: discord.Member = None
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        member = membre or interaction.user

        profile = self.get_target_profile(member)

        if profile is None:
            return await interaction.response.send_message(
                f"❌ Aucune fiche enregistrée pour {member.mention}.",
                ephemeral=True
            )

        await interaction.response.send_message(
            embed=self.create_profile_embed(
                member,
                profile
            ),
            ephemeral=True
        )

    # ======================================================
    # /CONFIG_MATRI
    # ======================================================

    @app_commands.command(
        name="config_matri",
        description="Actualiser le registre officiel des matricules."
    )
    @app_commands.guild_only()
    async def config_matri(
        self,
        interaction: discord.Interaction
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        if not can_manage_profiles(interaction.user):
            return await interaction.response.send_message(
                "⛔ Tu n'as pas l'autorisation de configurer le registre.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        updated = await self.update_registry()

        if not updated:
            return await interaction.followup.send(
                "❌ Impossible d'actualiser le registre. "
                "Vérifie la fonction correspondante dans bot.py.",
                ephemeral=True
            )

        await interaction.followup.send(
            "✅ Registre des matricules actualisé.",
            ephemeral=True
        )


# ==========================================================
# CHARGEMENT DU COG
# ==========================================================

async def setup(bot):
    await bot.add_cog(AgentProfiles(bot))
