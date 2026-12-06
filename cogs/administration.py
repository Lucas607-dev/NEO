
import discord
from discord import app_commands
from discord.ext import commands

import json
from datetime import datetime
from pathlib import Path

from config import CHANNELS, ADMIN_ROLE_KEYS
from utils.storage import save_db, DATA_DIR
from utils.helpers import (
    is_super_admin,
    has_any_role,
    send_log,
)


class Administration(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # ======================================================
    # PERMISSIONS
    # ======================================================

    async def require_permission(self, interaction, permission):
        if is_super_admin(interaction.user):
            return True

        if not getattr(interaction.permissions, permission, False):
            await interaction.response.send_message(
                "⛔ Tu ne possèdes pas la permission nécessaire.",
                ephemeral=True
            )
            return False

        return True

    async def require_admin_staff(self, interaction):
        if is_super_admin(interaction.user):
            return True

        if has_any_role(interaction.user, ADMIN_ROLE_KEYS):
            return True

        await interaction.response.send_message(
            "⛔ Cette commande est réservée à l'administration.",
            ephemeral=True
        )
        return False

    # ======================================================
    # PURGE
    # ======================================================

    @app_commands.command(
        name="purge",
        description="Supprimer plusieurs messages d'un salon."
    )
    @app_commands.describe(
        nombre="Nombre de messages à supprimer (1 à 100)"
    )
    @app_commands.guild_only()
    async def purge(
        self,
        interaction: discord.Interaction,
        nombre: app_commands.Range[int, 1, 100]
    ):

        if not await self.require_permission(interaction, "manage_messages"):
            return

        bot_permissions = interaction.channel.permissions_for(
            interaction.guild.me
        )

        if not bot_permissions.manage_messages:
            return await interaction.response.send_message(
                "⛔ Le bot ne possède pas la permission Gérer les messages.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        try:
            deleted = await interaction.channel.purge(limit=nombre)

            count = len(deleted)

            await interaction.followup.send(
                f"🧹 **{count} message(s) supprimé(s).**",
                ephemeral=True
            )

            await send_log(
                self.bot,
                "🧹 Purge de messages",
                (
                    f"**Auteur :** {interaction.user.mention}\n"
                    f"**Salon :** {interaction.channel.mention}\n"
                    f"**Messages supprimés :** {count}"
                ),
                discord.Color.orange()
            )

        except discord.Forbidden:
            await interaction.followup.send(
                "⛔ Le bot ne peut pas supprimer ces messages.",
                ephemeral=True
            )

        except discord.HTTPException:
            await interaction.followup.send(
                "⚠️ Une erreur Discord empêche la suppression.",
                ephemeral=True
            )

    # ======================================================
    # SLOWMODE
    # ======================================================

    @app_commands.command(
        name="slowmode",
        description="Modifier le délai entre les messages d'un salon."
    )
    @app_commands.describe(
        secondes="Délai en secondes (0 à 21600)"
    )
    @app_commands.guild_only()
    async def slowmode(
        self,
        interaction: discord.Interaction,
        secondes: app_commands.Range[int, 0, 21600]
    ):

        if not await self.require_permission(interaction, "manage_channels"):
            return

        if not interaction.channel.permissions_for(
            interaction.guild.me
        ).manage_channels:
            return await interaction.response.send_message(
                "⛔ Le bot ne possède pas la permission Gérer les salons.",
                ephemeral=True
            )

        try:
            await interaction.channel.edit(slowmode_delay=secondes)

            await interaction.response.send_message(
                f"🕒 Slowmode réglé sur **{secondes} seconde(s)**."
            )

            await send_log(
                self.bot,
                "🕒 Modification du slowmode",
                (
                    f"**Auteur :** {interaction.user.mention}\n"
                    f"**Salon :** {interaction.channel.mention}\n"
                    f"**Nouvelle valeur :** {secondes} seconde(s)"
                )
            )

        except discord.Forbidden:
            await interaction.response.send_message(
                "⛔ Le bot ne peut pas modifier ce salon.",
                ephemeral=True
            )

        except discord.HTTPException:
            await interaction.response.send_message(
                "⚠️ Impossible de modifier le slowmode.",
                ephemeral=True
            )

    # ======================================================
    # VERROUILLAGE
    # ======================================================

    @app_commands.command(
        name="lock",
        description="Verrouiller le salon actuel."
    )
    @app_commands.guild_only()
    async def lock(self, interaction: discord.Interaction):

        if not await self.require_permission(interaction, "manage_channels"):
            return

        if not interaction.channel.permissions_for(
            interaction.guild.me
        ).manage_channels:
            return await interaction.response.send_message(
                "⛔ Le bot ne possède pas la permission Gérer les salons.",
                ephemeral=True
            )

        try:
            overwrite = interaction.channel.overwrites_for(
                interaction.guild.default_role
            )

            overwrite.send_messages = False

            await interaction.channel.set_permissions(
                interaction.guild.default_role,
                overwrite=overwrite
            )

            await interaction.response.send_message(
                "🔒 **Salon verrouillé.**"
            )

            await send_log(
                self.bot,
                "🔒 Salon verrouillé",
                (
                    f"**Salon :** {interaction.channel.mention}\n"
                    f"**Auteur :** {interaction.user.mention}"
                ),
                discord.Color.orange()
            )

        except discord.Forbidden:
            await interaction.response.send_message(
                "⛔ Le bot ne peut pas verrouiller ce salon.",
                ephemeral=True
            )

        except discord.HTTPException:
            await interaction.response.send_message(
                "⚠️ Impossible de verrouiller ce salon.",
                ephemeral=True
            )

    # ======================================================
    # DÉVERROUILLAGE
    # ======================================================

    @app_commands.command(
        name="unlock",
        description="Déverrouiller le salon actuel."
    )
    @app_commands.guild_only()
    async def unlock(self, interaction: discord.Interaction):

        if not await self.require_permission(interaction, "manage_channels"):
            return

        if not interaction.channel.permissions_for(
            interaction.guild.me
        ).manage_channels:
            return await interaction.response.send_message(
                "⛔ Le bot ne possède pas la permission Gérer les salons.",
                ephemeral=True
            )

        try:
            overwrite = interaction.channel.overwrites_for(
                interaction.guild.default_role
            )

            overwrite.send_messages = None

            await interaction.channel.set_permissions(
                interaction.guild.default_role,
                overwrite=overwrite
            )

            await interaction.response.send_message(
                "🔓 **Salon déverrouillé.**"
            )

            await send_log(
                self.bot,
                "🔓 Salon déverrouillé",
                (
                    f"**Salon :** {interaction.channel.mention}\n"
                    f"**Auteur :** {interaction.user.mention}"
                ),
                discord.Color.green()
            )

        except discord.Forbidden:
            await interaction.response.send_message(
                "⛔ Le bot ne peut pas déverrouiller ce salon.",
                ephemeral=True
            )

        except discord.HTTPException:
            await interaction.response.send_message(
                "⚠️ Impossible de déverrouiller ce salon.",
                ephemeral=True
            )

    # ======================================================
    # SAUVEGARDE
    # ======================================================

    @app_commands.command(
        name="backup",
        description="Créer une sauvegarde de la base de données."
    )
    @app_commands.guild_only()
    async def backup(self, interaction: discord.Interaction):

        if not await self.require_admin_staff(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)

            target = DATA_DIR / "backups"
            target.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

            path = target / f"backup_{timestamp}.json"

            path.write_text(
                json.dumps(
                    self.bot.db,
                    ensure_ascii=False,
                    indent=2
                ),
                encoding="utf-8"
            )

            await interaction.followup.send(
                "✅ **Sauvegarde créée avec succès.**",
                file=discord.File(path),
                ephemeral=True
            )

            await send_log(
                self.bot,
                "💾 Sauvegarde créée",
                (
                    f"**Auteur :** {interaction.user.mention}\n"
                    f"**Fichier :** `{path.name}`"
                ),
                discord.Color.green()
            )

        except (OSError, TypeError, ValueError):
            await interaction.followup.send(
                "⛔ Impossible de créer la sauvegarde.",
                ephemeral=True
            )

    # ======================================================
    # MODE MAINTENANCE
    # ======================================================

    @app_commands.command(
        name="maintenance",
        description="Activer, désactiver ou consulter la maintenance."
    )
    @app_commands.describe(
        active="Activer ou désactiver la maintenance. Laisser vide pour consulter."
    )
    @app_commands.guild_only()
    async def maintenance(
        self,
        interaction: discord.Interaction,
        active: bool = None
    ):

        if not await self.require_admin_staff(interaction):
            return

        db = self.bot.db
        settings = db.setdefault("settings", {})

        if active is None:
            current = settings.get("maintenance", False)

            return await interaction.response.send_message(
                f"🛠️ Maintenance actuellement "
                f"**{'activée' if current else 'désactivée'}**.",
                ephemeral=True
            )

        settings["maintenance"] = active
        save_db(db)

        await interaction.response.send_message(
            "🔴 Maintenance activée."
            if active else
            "🟢 Maintenance désactivée."
        )

        await send_log(
            self.bot,
            "🛠️ Mode maintenance modifié",
            (
                f"**État :** {'Activé' if active else 'Désactivé'}\n"
                f"**Auteur :** {interaction.user.mention}"
            )
        )

    # ======================================================
    # JOURNAUX
    # ======================================================

    @app_commands.command(
        name="logs",
        description="Consulter les dernières opérations administratives."
    )
    @app_commands.guild_only()
    async def logs(self, interaction: discord.Interaction):

        if not await self.require_admin_staff(interaction):
            return

        rows = self.bot.db.get("history", [])

        if not rows:
            return await interaction.response.send_message(
                "📭 Aucun historique enregistré.",
                ephemeral=True
            )

        lines = [
            (
                f"• **{row.get('action', 'Action inconnue')}** — "
                f"{row.get('details', '')} "
                f"(par {row.get('actor', 'Inconnu')})"
            )
            for row in rows[-15:]
        ]

        embed = discord.Embed(
            title="📚 Journaux administratifs",
            description="\n".join(lines)[:4000],
            color=discord.Color.from_rgb(20, 45, 85)
        )

        embed.set_footer(
            text="Police Nationale • 15 dernières opérations maximum"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # STATISTIQUES
    # ======================================================

    @app_commands.command(
        name="statistiques",
        description="Afficher les statistiques générales de la Police Nationale."
    )
    @app_commands.guild_only()
    async def statistiques(self, interaction: discord.Interaction):

        db = self.bot.db

        matricules = db.get("matricules", {})
        profiles = db.get("agent_profiles", {})
        sanctions = db.get("sanctions", {})
        absences = db.get("absences", {})

        profile_ids = {
            str(profile.get("user_id") or user_id)
            for user_id, profile in profiles.items()
            if isinstance(profile, dict)
            and profile.get("status") != "Refusée"
            and profile.get("matricule")
        }

        matricule_ids = {
            str(user_id)
            for user_id, data in matricules.items()
            if isinstance(data, dict)
            and data.get("matricule")
        }

        agents = len(profile_ids | matricule_ids)

        sanction_count = sum(
            len(rows)
            for rows in sanctions.values()
            if isinstance(rows, list)
        )

        active_absences = sum(
            1
            for value in absences.values()
            if isinstance(value, dict) and value.get("active")
        )

        embed = discord.Embed(
            title="📊 Statistiques de la Police Nationale",
            description="État général du système de gestion.",
            color=discord.Color.from_rgb(20, 45, 85)
        )

        embed.add_field(
            name="👮 Personnel",
            value=f"**{agents}** agent(s) matriculé(s)",
            inline=True
        )

        embed.add_field(
            name="⚖️ Discipline",
            value=f"**{sanction_count}** sanction(s)",
            inline=True
        )

        embed.add_field(
            name="📅 Absences",
            value=f"**{active_absences}** absence(s) active(s)",
            inline=True
        )

        embed.set_footer(
            text="Police Nationale • Statistiques internes"
        )

        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(Administration(bot))
