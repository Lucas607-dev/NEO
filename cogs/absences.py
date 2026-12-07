
import discord
from discord import app_commands
from discord.ext import commands

from config import ROLES, MANAGEMENT_ROLE_KEYS
from utils.storage import save_db, next_id, add_history
from utils.helpers import (
    send_log,
    can_manage_target,
    is_super_admin,
    has_any_role,
)


class Absences(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.bot.db.setdefault("absences", {})

    # ======================================================
    # AUTORISATIONS
    # ======================================================

    def can_manage_absences(self, member):
        return (
            is_super_admin(member)
            or has_any_role(member, MANAGEMENT_ROLE_KEYS)
        )

    async def check_manager(self, interaction):
        if not self.can_manage_absences(interaction.user):
            await interaction.response.send_message(
                "⛔ Tu n'as pas l'autorisation de gérer les absences.",
                ephemeral=True
            )
            return False

        return True

    async def check_target(self, interaction, member):
        if not can_manage_target(interaction.user, member):
            await interaction.followup.send(
                "⛔ **Hiérarchie insuffisante.**\n"
                "Tu ne peux pas gérer l'absence d'un membre de grade égal "
                "ou supérieur au tien, ni ton propre compte.",
                ephemeral=True
            )
            return False

        return True

    # ======================================================
    # OUTILS
    # ======================================================

    def get_db(self):
        db = self.bot.db
        db.setdefault("absences", {})
        return db

    def get_absence_role(self, guild):
        role_id = ROLES.get("absence")

        if not role_id:
            return None

        return guild.get_role(int(role_id))

    # ======================================================
    # ENREGISTRER UNE ABSENCE
    # ======================================================

    @app_commands.command(
        name="absence",
        description="Enregistrer une absence pour un agent."
    )
    @app_commands.describe(
        membre="Agent concerné",
        motif="Motif de l'absence"
    )
    @app_commands.guild_only()
    async def absence(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        motif: str
    ):

        if not await self.check_manager(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if not await self.check_target(interaction, membre):
            return

        motif = motif.strip()

        if not motif or len(motif) > 1000:
            return await interaction.followup.send(
                "⚠️ Le motif doit contenir entre 1 et 1000 caractères.",
                ephemeral=True
            )

        db = self.get_db()
        uid = str(membre.id)

        existing = db["absences"].get(uid)

        if existing and existing.get("active", True):
            return await interaction.followup.send(
                "⚠️ Cet agent possède déjà une absence active.",
                ephemeral=True
            )

        role = self.get_absence_role(interaction.guild)

        if role is None:
            return await interaction.followup.send(
                "⛔ Le rôle Absence est introuvable dans config.py.",
                ephemeral=True
            )

        bot_member = interaction.guild.me

        if bot_member is None or role >= bot_member.top_role:
            return await interaction.followup.send(
                "⛔ Le rôle Absence doit être placé sous le rôle du bot.",
                ephemeral=True
            )

        try:
            await membre.add_roles(
                role,
                reason=f"Absence enregistrée par {interaction.user}"
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "⛔ Je ne peux pas attribuer le rôle Absence. "
                "Vérifie mes permissions et la position de mon rôle.",
                ephemeral=True
            )
        except discord.HTTPException:
            return await interaction.followup.send(
                "⛔ Une erreur Discord empêche l'attribution du rôle.",
                ephemeral=True
            )

        aid = str(next_id(db, "absence"))

        db["absences"][uid] = {
            "id": aid,
            "reason": motif,
            "author": str(interaction.user),
            "author_id": str(interaction.user.id),
            "active": True,
            "validated": False,
            "created_at": discord.utils.utcnow().isoformat()
        }

        add_history(
            db,
            "Absence enregistrée",
            interaction.user,
            membre,
            motif
        )

        save_db(db)

        await interaction.followup.send(
            f"✅ Absence enregistrée pour {membre.mention} (`#{aid}`).",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📅 Absence enregistrée",
            f"**Agent :** {membre.mention}\n"
            f"**Responsable :** {interaction.user.mention}\n"
            f"**Motif :** {motif}"
        )

    # ======================================================
    # LISTE DES ABSENCES
    # ======================================================

    @app_commands.command(
        name="liste_absences",
        description="Afficher les absences actives."
    )
    @app_commands.guild_only()
    async def absences(self, interaction: discord.Interaction):

        db = self.get_db()
        rows = []

        for uid, row in db["absences"].items():

            if not row.get("active", True):
                continue

            member = interaction.guild.get_member(int(uid))
            name = member.mention if member else f"`{uid}`"

            status = (
                "🟢 Validée"
                if row.get("validated")
                else "🟠 En attente"
            )

            rows.append(
                f"• {name} — {status}\n"
                f"Motif : {row.get('reason', 'Non renseigné')}\n"
                f"Référence : `#{row.get('id', '?')}`"
            )

        if not rows:
            return await interaction.response.send_message(
                "📭 Aucune absence active.",
                ephemeral=True
            )

        description = ""
        displayed = 0

        for row_text in rows:
            if len(description) + len(row_text) + 2 > 4000:
                break

            description += row_text + "\n\n"
            displayed += 1

        if displayed < len(rows):
            description += (
                f"\n… et {len(rows) - displayed} autre(s) absence(s)."
            )

        embed = discord.Embed(
            title="📅 Gestion des absences",
            description=description,
            color=discord.Color.orange()
        )

        embed.set_footer(
            text=f"{len(rows)} absence(s) active(s)"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # VALIDER UNE ABSENCE
    # ======================================================

    @app_commands.command(
        name="valider_absence",
        description="Valider l'absence d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def valider_absence(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not await self.check_manager(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if not await self.check_target(interaction, membre):
            return

        db = self.get_db()
        row = db["absences"].get(str(membre.id))

        if not row or not row.get("active", True):
            return await interaction.followup.send(
                "⚠️ Aucune absence active trouvée pour cet agent.",
                ephemeral=True
            )

        if row.get("validated"):
            return await interaction.followup.send(
                "Cette absence est déjà validée.",
                ephemeral=True
            )

        row["validated"] = True
        row["validated_by"] = str(interaction.user.id)
        row["validated_at"] = discord.utils.utcnow().isoformat()

        add_history(
            db,
            "Absence validée",
            interaction.user,
            membre
        )

        save_db(db)

        await interaction.followup.send(
            f"✅ Absence de {membre.mention} validée. "
            "Le rôle Absence est conservé.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "Absence validée",
            f"**Agent :** {membre.mention}\n"
            f"**Responsable :** {interaction.user.mention}"
        )

    # ======================================================
    # REFUSER UNE ABSENCE
    # ======================================================

    @app_commands.command(
        name="refuser_absence",
        description="Refuser l'absence d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def refuser_absence(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not await self.check_manager(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if not await self.check_target(interaction, membre):
            return

        db = self.get_db()
        row = db["absences"].get(str(membre.id))

        if not row or not row.get("active", True):
            return await interaction.followup.send(
                "⚠️ Aucune absence active trouvée pour cet agent.",
                ephemeral=True
            )

        role = self.get_absence_role(interaction.guild)

        if role and role in membre.roles:
            try:
                await membre.remove_roles(
                    role,
                    reason=f"Absence refusée par {interaction.user}"
                )
            except discord.Forbidden:
                return await interaction.followup.send(
                    "⛔ Je ne peux pas retirer le rôle Absence.",
                    ephemeral=True
                )
            except discord.HTTPException:
                return await interaction.followup.send(
                    "⛔ Une erreur Discord empêche le retrait du rôle.",
                    ephemeral=True
                )

        row["active"] = False
        row["validated"] = False
        row["refused_by"] = str(interaction.user.id)
        row["refused_at"] = discord.utils.utcnow().isoformat()

        add_history(
            db,
            "Absence refusée",
            interaction.user,
            membre
        )

        save_db(db)

        await interaction.followup.send(
            f"❌ Absence de {membre.mention} refusée et retirée.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "Absence refusée",
            f"**Agent :** {membre.mention}\n"
            f"**Responsable :** {interaction.user.mention}"
        )

    # ======================================================
    # FIN D'ABSENCE
    # ======================================================

    @app_commands.command(
        name="fin_absence",
        description="Terminer l'absence d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def fin_absence(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not await self.check_manager(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if not await self.check_target(interaction, membre):
            return

        db = self.get_db()
        row = db["absences"].get(str(membre.id))

        if not row or not row.get("active", True):
            return await interaction.followup.send(
                "⚠️ Aucune absence active trouvée pour cet agent.",
                ephemeral=True
            )

        role = self.get_absence_role(interaction.guild)

        if role and role in membre.roles:
            try:
                await membre.remove_roles(
                    role,
                    reason=f"Fin d'absence par {interaction.user}"
                )
            except discord.Forbidden:
                return await interaction.followup.send(
                    "⛔ Je ne peux pas retirer le rôle Absence.",
                    ephemeral=True
                )
            except discord.HTTPException:
                return await interaction.followup.send(
                    "⛔ Une erreur Discord empêche le retrait du rôle.",
                    ephemeral=True
                )

        row["active"] = False
        row["ended_at"] = discord.utils.utcnow().isoformat()
        row["ended_by"] = str(interaction.user.id)

        add_history(
            db,
            "Fin d'absence",
            interaction.user,
            membre
        )

        save_db(db)

        await interaction.followup.send(
            f"✅ Absence terminée pour {membre.mention}.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "Fin d'absence",
            f"**Agent :** {membre.mention}\n"
            f"**Responsable :** {interaction.user.mention}"
        )


async def setup(bot):
    await bot.add_cog(Absences(bot))
