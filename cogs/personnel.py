
import re
import discord
from discord import app_commands
from discord.ext import commands

from config import ROLES, GRADE_PRIORITY, MANAGEMENT_ROLE_KEYS, GUILD_ID
from utils.storage import save_db, add_history
from utils.helpers import (
    get_grade,
    member_display,
    send_log,
    can_manage_target,
    get_authority_level,
    AUTHORITY_LEVELS,
    is_super_admin,
    has_any_role,
)


MATRICULE_PATTERN = re.compile(
    r"^PN-(?:0[0-9]|[1-9][0-9]|100)$"
)


class Personnel(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.bot.db.setdefault("agent_profiles", {})
        self.bot.db.setdefault("matricules", {})
        self.bot.db.setdefault("notes", {})
        self.bot.db.setdefault("sanctions", {})
        self.bot.db.setdefault("history", [])

    # ======================================================
    # OUTILS INTERNES
    # ======================================================

    def is_correct_guild(self, interaction):
        return (
            interaction.guild is not None
            and interaction.guild.id == GUILD_ID
        )

    def can_manage_personnel(self, member):
        if is_super_admin(member):
            return True

        return (
            get_authority_level(member) > 0
            and has_any_role(member, MANAGEMENT_ROLE_KEYS)
        )

    async def check_target(self, interaction, member):
        if not self.can_manage_personnel(interaction.user):
            await interaction.followup.send(
                "⛔ Tu n'as pas l'autorisation de gérer le personnel.",
                ephemeral=True
            )
            return False

        if not can_manage_target(interaction.user, member):
            await interaction.followup.send(
                "⛔ **Hiérarchie insuffisante.**\n"
                "Tu ne peux pas intervenir sur un membre de grade égal "
                "ou supérieur au tien, ni sur ton propre compte.",
                ephemeral=True
            )
            return False

        return True

    def get_profile(self, member):
        profiles = self.bot.db.setdefault("agent_profiles", {})
        legacy = self.bot.db.setdefault("matricules", {})

        profile = profiles.get(str(member.id), {})
        old_profile = legacy.get(str(member.id), {})

        if not isinstance(profile, dict):
            profile = {}

        if not isinstance(old_profile, dict):
            old_profile = {}

        if profile.get("status") == "Refusée":
            profile = {}

        return profile, old_profile

    async def refresh_registry(self):
        updater = getattr(
            self.bot,
            "update_matricule_registry",
            None
        )

        if updater:
            try:
                await updater()
            except Exception as error:
                print(f"[REGISTRE] Actualisation impossible : {error!r}")

    def matricule_is_used(self, matricule, excluded_user_id=None):
        profiles = self.bot.db.setdefault("agent_profiles", {})
        legacy = self.bot.db.setdefault("matricules", {})

        excluded_user_id = str(excluded_user_id) if excluded_user_id else None

        for user_id, profile in profiles.items():
            if str(user_id) == excluded_user_id:
                continue

            if not isinstance(profile, dict):
                continue

            if profile.get("status") == "Refusée":
                continue

            existing = str(
                profile.get("matricule", "")
            ).upper().replace(" ", "")

            if existing == matricule:
                return True

        for user_id, entry in legacy.items():
            if str(user_id) == excluded_user_id:
                continue

            if not isinstance(entry, dict):
                continue

            existing = str(
                entry.get("matricule", "")
            ).upper().replace(" ", "")

            if existing != matricule:
                continue

            profile = profiles.get(str(user_id), {})

            if not isinstance(profile, dict):
                profile = {}

            if profile.get("status") != "Refusée":
                return True

        return False

    # ======================================================
    # FICHE ADMINISTRATIVE
    # ======================================================

    @app_commands.command(
        name="fiche",
        description="Consulter la fiche administrative d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def fiche(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        profile, old_profile = self.get_profile(membre)

        matricule = (
            profile.get("matricule")
            or old_profile.get("matricule")
            or "Non attribué"
        )

        notes = self.bot.db.setdefault(
            "notes", {}
        ).get(str(membre.id), [])

        sanctions = self.bot.db.setdefault(
            "sanctions", {}
        ).get(str(membre.id), [])

        embed = discord.Embed(
            title="📋 Fiche administrative",
            description=f"Agent : {membre.mention}",
            color=discord.Color.from_rgb(20, 45, 85)
        )

        embed.set_thumbnail(url=membre.display_avatar.url)

        embed.add_field(
            name="Matricule",
            value=f"`{matricule}`",
            inline=True
        )

        embed.add_field(
            name="Grade",
            value=get_grade(membre),
            inline=True
        )

        embed.add_field(
            name="Identifiant Discord",
            value=f"`{membre.id}`",
            inline=False
        )

        embed.add_field(
            name="Notes",
            value=str(len(notes)),
            inline=True
        )

        embed.add_field(
            name="Sanctions",
            value=str(len(sanctions)),
            inline=True
        )

        if profile:
            embed.add_field(
                name="Statut de la fiche",
                value=profile.get("status", "Inconnu"),
                inline=False
            )

        embed.set_footer(
            text="Police Nationale • Dossier du personnel"
        )

        await interaction.response.send_message(embed=embed)

    # ======================================================
    # DOSSIER
    # ======================================================

    @app_commands.command(
        name="dossier",
        description="Consulter le résumé du dossier d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def dossier(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        notes = self.bot.db.setdefault(
            "notes", {}
        ).get(str(membre.id), [])

        sanctions = self.bot.db.setdefault(
            "sanctions", {}
        ).get(str(membre.id), [])

        embed = discord.Embed(
            title="📁 Dossier de l'agent",
            description=f"Agent : {membre.mention}",
            color=discord.Color.blurple()
        )

        embed.add_field(
            name="Notes",
            value=str(len(notes)),
            inline=True
        )

        embed.add_field(
            name="Sanctions",
            value=str(len(sanctions)),
            inline=True
        )

        await interaction.response.send_message(embed=embed)

    # ======================================================
    # NOTES ADMINISTRATIVES
    # ======================================================

    @app_commands.command(
        name="note",
        description="Ajouter une note administrative à un agent."
    )
    @app_commands.describe(
        membre="Agent concerné",
        motif="Motif de la note"
    )
    @app_commands.guild_only()
    async def note(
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

        if not await self.check_target(interaction, membre):
            return

        motif = motif.strip()[:1000]

        if not motif:
            return await interaction.followup.send(
                "❌ Le motif ne peut pas être vide.",
                ephemeral=True
            )

        db = self.bot.db
        db.setdefault("notes", {})

        db["notes"].setdefault(str(membre.id), []).append({
            "author": str(interaction.user),
            "author_id": str(interaction.user.id),
            "reason": motif
        })

        add_history(
            db,
            "Note ajoutée",
            interaction.user,
            membre,
            motif
        )

        save_db(db)

        await interaction.followup.send(
            f"✅ Note ajoutée au dossier de {membre.mention}.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📝 Note administrative",
            f"{interaction.user.mention} → {membre.mention}\n"
            f"**Motif :** {motif}"
        )

    # ======================================================
    # CONSULTER LES NOTES
    # ======================================================

    @app_commands.command(
        name="notes",
        description="Consulter les notes administratives d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def notes(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        notes = self.bot.db.setdefault(
            "notes", {}
        ).get(str(membre.id), [])

        if not notes:
            return await interaction.response.send_message(
                "Aucune note enregistrée.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="📝 Notes administratives",
            description=f"Agent : {membre.mention}",
            color=discord.Color.blurple()
        )

        for index, note in enumerate(notes[-10:], 1):
            embed.add_field(
                name=f"Note {index}",
                value=(
                    f"{note.get('reason', 'Aucun motif')}\n"
                    f"**Par :** {note.get('author', 'Inconnu')}"
                )[:1024],
                inline=False
            )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # HISTORIQUE
    # ======================================================

    @app_commands.command(
        name="historique",
        description="Consulter l'historique administratif."
    )
    @app_commands.describe(
        membre="Filtrer sur un agent (facultatif)"
    )
    @app_commands.guild_only()
    async def historique(
        self,
        interaction: discord.Interaction,
        membre: discord.Member = None
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        history = self.bot.db.setdefault("history", [])

        rows = [
            entry
            for entry in history
            if membre is None
            or entry.get("target") == str(membre.id)
        ]

        if not rows:
            return await interaction.response.send_message(
                "Aucun historique trouvé.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="📚 Historique administratif",
            color=discord.Color.blurple()
        )

        for entry in rows[-10:]:
            embed.add_field(
                name=entry.get("action", "Action inconnue")[:256],
                value=(
                    f"{entry.get('details', 'Aucun détail')}\n"
                    f"**Auteur :** {entry.get('actor', 'Inconnu')}"
                )[:1024],
                inline=False
            )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # EFFECTIFS
    # ======================================================

    @app_commands.command(
        name="effectifs",
        description="Afficher les effectifs de la Police Nationale."
    )
    @app_commands.guild_only()
    async def effectifs(self, interaction: discord.Interaction):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        guild = interaction.guild

        if not guild.chunked:
            try:
                await guild.chunk(cache=True)
            except discord.HTTPException:
                pass

        groups = {}

        for member in guild.members:
            grade = get_grade(member)

            if grade != "Agent":
                groups.setdefault(grade, []).append(member.display_name)

        if not groups:
            return await interaction.response.send_message(
                "Aucun agent détecté. Vérifie l'intent Membres du serveur.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="👮 Effectifs de la Police Nationale",
            color=discord.Color.from_rgb(20, 45, 85)
        )

        total = 0

        for grade, names in groups.items():
            total += len(names)

            value = "\n".join(names[:20])

            if len(names) > 20:
                value += f"\n... et {len(names) - 20} autres"

            embed.add_field(
                name=f"{grade} ({len(names)})",
                value=value[:1024],
                inline=False
            )

        embed.set_footer(text=f"Effectif total : {total}")

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # /FORCER_MATRICULE
    # ======================================================

    @app_commands.command(
        name="forcer_matricule",
        description="Attribuer ou modifier directement le matricule d'un agent."
    )
    @app_commands.describe(
        membre="Agent concerné",
        matricule="Matricule entre PN-00 et PN-100"
    )
    @app_commands.guild_only()
    async def forcer_matricule(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        matricule: str
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        if membre.bot:
            return await interaction.followup.send(
                "⛔ Impossible d'attribuer un matricule à un bot.",
                ephemeral=True
            )

        if not await self.check_target(interaction, membre):
            return

        matricule = matricule.upper().replace(" ", "")

        if not MATRICULE_PATTERN.fullmatch(matricule):
            return await interaction.followup.send(
                "⛔ Format invalide. Exemple : `PN-04`.\n"
                "Les matricules vont de `PN-00` à `PN-100`.",
                ephemeral=True
            )

        if self.matricule_is_used(matricule, membre.id):
            return await interaction.followup.send(
                f"⛔ Le matricule **{matricule}** est déjà attribué.",
                ephemeral=True
            )

        db = self.bot.db
        profiles = db.setdefault("agent_profiles", {})
        legacy = db.setdefault("matricules", {})

        profile = profiles.get(str(membre.id))

        if not isinstance(profile, dict):
            profile = {
                "user_id": str(membre.id),
                "grade": get_grade(membre),
                "rp_name": membre.display_name,
                "roblox": "Non renseigné",
                "status": "À compléter",
                "created_by": str(interaction.user.id)
            }

        profile["matricule"] = matricule
        profiles[str(membre.id)] = profile

        legacy[str(membre.id)] = {
            "matricule": matricule
        }

        add_history(
            db,
            "Matricule attribué ou modifié",
            interaction.user,
            membre,
            matricule
        )

        save_db(db)

        await self.refresh_registry()

        try:
            await membre.edit(
                nick=member_display(membre, matricule),
                reason=f"Attribution du matricule par {interaction.user}"
            )

        except discord.Forbidden:
            await interaction.followup.send(
                f"⚠️ Matricule **{matricule}** enregistré, mais je ne peux "
                "pas modifier le pseudo de cet agent. Vérifie la hiérarchie "
                "des rôles du bot.",
                ephemeral=True
            )

            await send_log(
                self.bot,
                "📋 Matricule attribué",
                f"**Agent :** {membre.mention}\n"
                f"**Matricule :** {matricule}\n"
                f"**Auteur :** {interaction.user.mention}\n"
                "**Attention :** pseudo non modifié."
            )
            return

        except discord.HTTPException as error:
            print(f"[MATRICULE] Erreur de pseudo : {error!r}")

            await interaction.followup.send(
                f"⚠️ Matricule **{matricule}** enregistré, mais "
                "la modification du pseudo a échoué.",
                ephemeral=True
            )
            return

        await interaction.followup.send(
            f"✅ Matricule **{matricule}** attribué à {membre.mention}.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📋 Matricule attribué",
            f"**Agent :** {membre.mention}\n"
            f"**Matricule :** {matricule}\n"
            f"**Auteur :** {interaction.user.mention}",
            discord.Color.green()
        )

    # ======================================================
    # RETIRER UN MATRICULE
    # ======================================================

    @app_commands.command(
        name="retirer_matricule",
        description="Retirer le matricule d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def retirer_matricule(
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

        if not await self.check_target(interaction, membre):
            return

        db = self.bot.db
        legacy = db.setdefault("matricules", {})
        profiles = db.setdefault("agent_profiles", {})

        old = legacy.pop(str(membre.id), None)

        profile = profiles.get(str(membre.id))
        profile_matricule = None

        if isinstance(profile, dict) and profile.get("status") != "Refusée":
            profile_matricule = profile.pop("matricule", None)

        old_matricule = (
            old.get("matricule") if isinstance(old, dict) else None
        ) or profile_matricule

        if not old_matricule:
            return await interaction.followup.send(
                "⛔ Cet agent ne possède pas de matricule enregistré.",
                ephemeral=True
            )

        add_history(
            db,
            "Matricule retiré",
            interaction.user,
            membre,
            old_matricule
        )

        save_db(db)

        await self.refresh_registry()

        await interaction.followup.send(
            f"✅ Matricule **{old_matricule}** retiré de {membre.mention}.\n"
            "Le pseudo n'est pas modifié automatiquement.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📋 Matricule retiré",
            f"**Agent :** {membre.mention}\n"
            f"**Matricule :** {old_matricule}\n"
            f"**Auteur :** {interaction.user.mention}",
            discord.Color.orange()
        )

    # ======================================================
    # GRADE
    # ======================================================

    @app_commands.command(
        name="grade",
        description="Consulter le grade d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def grade(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        await interaction.response.send_message(
            f"🎖️ Grade de {membre.mention} : **{get_grade(membre)}**"
        )

    # ======================================================
    # PROMOTION
    # ======================================================

    @app_commands.command(
        name="promotion",
        description="Promouvoir un agent à un grade supérieur."
    )
    @app_commands.describe(
        membre="Agent concerné",
        grade_nom="Nom exact du nouveau grade"
    )
    @app_commands.guild_only()
    async def promotion(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        grade_nom: str
    ):

        await self.set_grade(interaction, membre, grade_nom)

    # ======================================================
    # RÉTROGRADATION
    # ======================================================

    @app_commands.command(
        name="retrogradation",
        description="Rétrograder un agent."
    )
    @app_commands.describe(
        membre="Agent concerné",
        grade_nom="Nom exact du nouveau grade"
    )
    @app_commands.guild_only()
    async def retrogradation(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        grade_nom: str
    ):

        await self.set_grade(interaction, membre, grade_nom)

    async def set_grade(self, interaction, membre, grade_name):

        if not self.is_correct_guild(interaction):
            return await interaction.response.send_message(
                "Commande réservée au serveur PN.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        if not await self.check_target(interaction, membre):
            return

        match = next(
            (
                (name, key)
                for name, key in GRADE_PRIORITY
                if name.lower() == grade_name.strip().lower()
            ),
            None
        )

        if not match:
            return await interaction.followup.send(
                "⛔ Grade inconnu. Vérifie les grades disponibles dans config.py.",
                ephemeral=True
            )

        name, key = match
        requested_level = AUTHORITY_LEVELS.get(key, 0)
        actor_level = get_authority_level(interaction.user)

        if (
            not is_super_admin(interaction.user)
            and requested_level >= actor_level
        ):
            return await interaction.followup.send(
                "⛔ Tu ne peux pas attribuer un grade égal ou supérieur au tien.",
                ephemeral=True
            )

        role_id = ROLES.get(key)
        role = interaction.guild.get_role(role_id) if role_id else None

        if role is None:
            return await interaction.followup.send(
                "⛔ Rôle introuvable dans le serveur.",
                ephemeral=True
            )

        grade_ids = {
            ROLES[grade_key]
            for _, grade_key in GRADE_PRIORITY
            if ROLES.get(grade_key)
        }

        remove = [
            current_role
            for current_role in membre.roles
            if current_role.id in grade_ids
        ]

        try:
            if remove:
                await membre.remove_roles(
                    *remove,
                    reason=f"Changement de grade par {interaction.user}"
                )

            await membre.add_roles(
                role,
                reason=f"Changement de grade par {interaction.user}"
            )

        except discord.Forbidden:
            return await interaction.followup.send(
                "⛔ Discord refuse cette modification. Vérifie la hiérarchie "
                "des rôles du bot.",
                ephemeral=True
            )

        except discord.HTTPException as error:
            print(f"[GRADE] Erreur Discord : {error!r}")

            return await interaction.followup.send(
                "⛔ Une erreur Discord empêche la modification du grade.",
                ephemeral=True
            )

        add_history(
            self.bot.db,
            "Grade modifié",
            interaction.user,
            membre,
            name
        )

        save_db(self.bot.db)

        await interaction.followup.send(
            f"✅ Grade de {membre.mention} modifié : **{name}**.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "🎖️ Changement de grade",
            f"**Agent :** {membre.mention}\n"
            f"**Nouveau grade :** {name}\n"
            f"**Auteur :** {interaction.user.mention}",
            discord.Color.green()
        )


async def setup(bot):
    await bot.add_cog(Personnel(bot))
