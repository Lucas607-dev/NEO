
import discord
from discord import app_commands
from discord.ext import commands, tasks

from datetime import timedelta

from config import ROLES, CHANNELS, SANCTION_MANAGER_ROLE_KEYS
from utils.storage import save_db, next_id, add_history
from utils.helpers import (
    send_log,
    can_manage_target,
    is_super_admin,
    has_any_role,
)


class Sanctions(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.bot.db.setdefault("sanctions", {})
        self.bot.db.setdefault("suspensions", {})

    async def cog_load(self):
        if not self.check_suspensions.is_running():
            self.check_suspensions.start()

    async def cog_unload(self):
        self.check_suspensions.cancel()

    # ======================================================
    # AUTORISATIONS
    # ======================================================

    def can_manage_sanctions(self, member):
        return (
            is_super_admin(member)
            or has_any_role(member, SANCTION_MANAGER_ROLE_KEYS)
        )

    async def check_manager(self, interaction):
        if not self.can_manage_sanctions(interaction.user):
            await interaction.response.send_message(
                "⛔ Tu n'as pas l'autorisation de gérer les sanctions.",
                ephemeral=True
            )
            return False

        return True

    async def check_target(self, interaction, member):
        if not can_manage_target(interaction.user, member):
            await interaction.followup.send(
                "⛔ **Hiérarchie insuffisante.**\n"
                "Tu ne peux pas intervenir sur un membre de grade égal "
                "ou supérieur au tien, ni sur ton propre compte.",
                ephemeral=True
            )
            return False

        return True

    # ======================================================
    # OUTILS
    # ======================================================

    async def get_channel(self, key):
        channel_id = CHANNELS.get(key)

        if not channel_id:
            return None

        channel = self.bot.get_channel(channel_id)

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                return None

        return channel

    async def send_sanction_channel(self, title, description):
        channel = await self.get_channel("sanctions")

        if channel is None:
            return

        embed = discord.Embed(
            title=title,
            description=description,
            color=discord.Color.red()
        )

        embed.set_footer(
            text="Police Nationale • Registre des sanctions"
        )

        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

    async def add_sanction(
        self,
        interaction,
        member,
        kind,
        reason,
        role_key=None
    ):
        """Enregistre une sanction et attribue son rôle éventuel."""

        db = self.bot.db
        db.setdefault("sanctions", {})
        db.setdefault("history", [])

        role = None

        if role_key:
            role_id = ROLES.get(role_key)
            role = interaction.guild.get_role(role_id) if role_id else None

            if role is None:
                await interaction.followup.send(
                    "⛔ Le rôle associé à cette sanction est introuvable.",
                    ephemeral=True
                )
                return False

            if role >= interaction.guild.me.top_role:
                await interaction.followup.send(
                    "⛔ Le rôle du bot doit être placé au-dessus du rôle "
                    "de sanction dans la hiérarchie Discord.",
                    ephemeral=True
                )
                return False

        sanction_id = str(next_id(db, "sanction"))

        record = {
            "id": sanction_id,
            "type": kind,
            "reason": reason,
            "author": str(interaction.user),
            "author_id": str(interaction.user.id),
            "active": True,
        }

        if role:
            try:
                await member.add_roles(
                    role,
                    reason=f"{kind} par {interaction.user}"
                )
            except discord.Forbidden:
                await interaction.followup.send(
                    "⛔ Discord refuse l'attribution du rôle. "
                    "Vérifie les permissions et la hiérarchie du bot.",
                    ephemeral=True
                )
                return False
            except discord.HTTPException:
                await interaction.followup.send(
                    "⛔ Une erreur Discord empêche l'attribution du rôle.",
                    ephemeral=True
                )
                return False

        db["sanctions"].setdefault(str(member.id), []).append(record)

        add_history(
            db,
            kind,
            interaction.user,
            member,
            f"#{sanction_id} — {reason}"
        )

        save_db(db)

        await self.send_sanction_channel(
            f"⚖️ {kind}",
            (
                f"**Identifiant :** `#{sanction_id}`\n"
                f"**Agent concerné :** {member.mention}\n"
                f"**Auteur :** {interaction.user.mention}\n"
                f"**Motif :** {reason}"
            )
        )

        await interaction.followup.send(
            f"✅ **{kind} enregistré.**\n"
            f"Agent : {member.mention}\n"
            f"Identifiant : `#{sanction_id}`",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "⚖️ Sanction enregistrée",
            (
                f"**Type :** {kind}\n"
                f"**Identifiant :** #{sanction_id}\n"
                f"**Agent :** {member.mention}\n"
                f"**Auteur :** {interaction.user.mention}\n"
                f"**Motif :** {reason}"
            ),
            discord.Color.red()
        )

        return True

    # ======================================================
    # AVERTISSEMENTS
    # ======================================================

    @app_commands.command(
        name="avertissement",
        description="Attribuer un avertissement à un agent."
    )
    @app_commands.describe(
        membre="Agent concerné",
        motif="Motif de l'avertissement"
    )
    @app_commands.guild_only()
    async def avertissement(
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
                "⛔ Le motif doit contenir entre 1 et 1000 caractères.",
                ephemeral=True
            )

        db = self.bot.db

        warnings = [
            sanction
            for sanction in db.get("sanctions", {}).get(str(membre.id), [])
            if sanction.get("type", "").startswith("Avertissement")
            and sanction.get("active")
        ]

        warning_number = min(len(warnings) + 1, 3)

        role_key = (
            "warn1" if warning_number == 1
            else "warn2" if warning_number == 2
            else "warn3"
        )

        await self.add_sanction(
            interaction,
            membre,
            f"Avertissement {warning_number}",
            motif,
            role_key
        )

    @app_commands.command(
        name="avertissements",
        description="Consulter les avertissements d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def avertissements(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        rows = [
            sanction
            for sanction in self.bot.db.get(
                "sanctions", {}
            ).get(str(membre.id), [])
            if "Avertissement" in sanction.get("type", "")
        ]

        if not rows:
            return await interaction.response.send_message(
                "✅ Aucun avertissement enregistré.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="⚖️ Historique des avertissements",
            description=f"Agent : {membre.mention}",
            color=discord.Color.orange()
        )

        for sanction in rows[-10:]:
            status = "Actif" if sanction.get("active") else "Annulé"

            embed.add_field(
                name=f"#{sanction.get('id')} — {sanction.get('type')}",
                value=(
                    f"**Motif :** {sanction.get('reason', 'Non renseigné')}\n"
                    f"**Statut :** {status}"
                )[:1024],
                inline=False
            )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # MISE À PIED TEMPORAIRE
    # ======================================================

    @app_commands.command(
        name="mise_a_pied",
        description="Suspendre temporairement un agent."
    )
    @app_commands.describe(
        membre="Agent concerné",
        duree_heures="Durée de la mise à pied, entre 1 et 720 heures",
        motif="Motif de la mise à pied"
    )
    @app_commands.guild_only()
    async def mise_a_pied(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        duree_heures: app_commands.Range[int, 1, 720],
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
                "⛔ Le motif doit contenir entre 1 et 1000 caractères.",
                ephemeral=True
            )

        db = self.bot.db
        db.setdefault("suspensions", {})

        if str(membre.id) in db["suspensions"]:
            return await interaction.followup.send(
                "⛔ Cet agent possède déjà une mise à pied enregistrée.",
                ephemeral=True
            )

        role_id = ROLES.get("suspension")
        suspension_role = (
            interaction.guild.get_role(role_id)
            if role_id else None
        )

        if suspension_role is None:
            return await interaction.followup.send(
                "⛔ Le rôle de mise à pied est introuvable dans config.py.",
                ephemeral=True
            )

        bot_member = interaction.guild.me

        if suspension_role >= bot_member.top_role:
            return await interaction.followup.send(
                "⛔ Le rôle de mise à pied doit être placé sous le rôle du bot.",
                ephemeral=True
            )

        if suspension_role in membre.roles:
            return await interaction.followup.send(
                "⛔ Cet agent possède déjà le rôle de mise à pied.",
                ephemeral=True
            )

        old_roles = [
            role
            for role in membre.roles
            if role != interaction.guild.default_role
        ]

        # Le bot doit pouvoir retirer tous les rôles concernés.
        unmanageable = [
            role
            for role in old_roles
            if role.managed or role >= bot_member.top_role
        ]

        if unmanageable:
            return await interaction.followup.send(
                "⛔ Je ne peux pas retirer tous les rôles de cet agent. "
                "Vérifie la hiérarchie et les rôles gérés par Discord.",
                ephemeral=True
            )

        sanction_id = str(next_id(db, "sanction"))
        expires_at = (
            discord.utils.utcnow()
            + timedelta(hours=duree_heures)
        )

        old_role_ids = [role.id for role in old_roles]

        # Enregistrement avant les modifications Discord.
        db["suspensions"][str(membre.id)] = {
            "sanction_id": sanction_id,
            "role_ids": old_role_ids,
            "expires_at": expires_at.isoformat(),
            "reason": motif,
            "author_id": str(interaction.user.id),
            "active": True,
        }

        record = {
            "id": sanction_id,
            "type": "Mise à pied",
            "reason": motif,
            "author": str(interaction.user),
            "author_id": str(interaction.user.id),
            "active": True,
            "duration_hours": duree_heures,
            "expires_at": expires_at.isoformat(),
        }

        db.setdefault("sanctions", {}).setdefault(
            str(membre.id), []
        ).append(record)

        add_history(
            db,
            "Mise à pied",
            interaction.user,
            membre,
            f"#{sanction_id} — {motif} — {duree_heures} heures"
        )

        save_db(db)

        try:
            await membre.add_roles(
                suspension_role,
                reason=f"Mise à pied par {interaction.user}"
            )

            if old_roles:
                await membre.remove_roles(
                    *old_roles,
                    reason=f"Mise à pied par {interaction.user}"
                )

        except (discord.Forbidden, discord.HTTPException) as error:
            print(f"[SANCTION] Erreur mise à pied : {error!r}")

            # Tentative de restauration immédiate en cas d'échec.
            try:
                if suspension_role in membre.roles:
                    await membre.remove_roles(suspension_role)

                roles_to_restore = [
                    role
                    for role in old_roles
                    if role not in membre.roles
                ]

                if roles_to_restore:
                    await membre.add_roles(*roles_to_restore)

            except discord.HTTPException:
                pass

            db["suspensions"].pop(str(membre.id), None)

            for sanction in db["sanctions"].get(str(membre.id), []):
                if str(sanction.get("id")) == sanction_id:
                    sanction["active"] = False

            save_db(db)

            return await interaction.followup.send(
                "⛔ La mise à pied n'a pas pu être appliquée. "
                "Vérifie les permissions et la hiérarchie du bot.",
                ephemeral=True
            )

        await interaction.followup.send(
            f"✅ Mise à pied appliquée à {membre.mention}.\n"
            f"**Durée :** {duree_heures} heure(s)\n"
            f"**Identifiant :** `#{sanction_id}`",
            ephemeral=True
        )

        await self.send_sanction_channel(
            "⚖️ Mise à pied",
            (
                f"**Identifiant :** `#{sanction_id}`\n"
                f"**Agent :** {membre.mention}\n"
                f"**Auteur :** {interaction.user.mention}\n"
                f"**Durée :** {duree_heures} heure(s)\n"
                f"**Motif :** {motif}"
            )
        )

        await send_log(
            self.bot,
            "⚖️ Mise à pied appliquée",
            (
                f"**Agent :** {membre.mention}\n"
                f"**Durée :** {duree_heures} heure(s)\n"
                f"**Motif :** {motif}\n"
                f"**Auteur :** {interaction.user.mention}"
            ),
            discord.Color.red()
        )

    # ======================================================
    # RESTAURATION AUTOMATIQUE DES RÔLES
    # ======================================================

    @tasks.loop(seconds=30)
    async def check_suspensions(self):

        db = self.bot.db
        suspensions = db.setdefault("suspensions", {})
        now = discord.utils.utcnow()

        for user_id, suspension in list(suspensions.items()):

            if not suspension.get("active", True):
                continue

            try:
                expires_at = discord.utils.parse_time(
                    suspension.get("expires_at", "")
                )
            except (TypeError, ValueError):
                continue

            if expires_at is None or now < expires_at:
                continue

            guild = self.bot.get_guild(
                __import__("config").GUILD_ID
            )

            if guild is None:
                continue

            try:
                member = guild.get_member(int(user_id))

                if member is None:
                    member = await guild.fetch_member(int(user_id))

            except (discord.NotFound, discord.HTTPException, ValueError):
                continue

            role_id = ROLES.get("suspension")
            suspension_role = (
                guild.get_role(role_id)
                if role_id else None
            )

            roles_to_restore = []

            for saved_role_id in suspension.get("role_ids", []):
                role = guild.get_role(int(saved_role_id))

                if (
                    role is not None
                    and not role.managed
                    and role < guild.me.top_role
                    and role not in member.roles
                ):
                    roles_to_restore.append(role)

            try:
                if suspension_role and suspension_role in member.roles:
                    await member.remove_roles(
                        suspension_role,
                        reason="Fin automatique de la mise à pied"
                    )

                if roles_to_restore:
                    await member.add_roles(
                        *roles_to_restore,
                        reason="Restauration des rôles après mise à pied"
                    )

            except (discord.Forbidden, discord.HTTPException) as error:
                print(
                    f"[SANCTION] Restauration impossible pour {user_id} : "
                    f"{error!r}"
                )
                continue

            suspension["active"] = False

            for sanction in db.get("sanctions", {}).get(user_id, []):
                if str(sanction.get("id")) == str(
                    suspension.get("sanction_id")
                ):
                    sanction["active"] = False
                    sanction["ended_at"] = now.isoformat()

            add_history(
                db,
                "Fin automatique de mise à pied",
                self.bot.user,
                member,
                f"Sanction #{suspension.get('sanction_id')}"
            )

            save_db(db)

            await send_log(
                self.bot,
                "✅ Fin automatique de mise à pied",
                f"**Agent :** {member.mention}\n"
                f"**Sanction :** #{suspension.get('sanction_id')}",
                discord.Color.green()
            )

    @check_suspensions.before_loop
    async def before_check_suspensions(self):
        await self.bot.wait_until_ready()

    # ======================================================
    # FIN MANUELLE DE MISE À PIED
    # ======================================================

    @app_commands.command(
        name="fin_mise_a_pied",
        description="Mettre fin à une mise à pied et restaurer les rôles."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def fin_mise_a_pied(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not await self.check_manager(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if not await self.check_target(interaction, membre):
            return

        db = self.bot.db
        suspension = db.setdefault(
            "suspensions", {}
        ).get(str(membre.id))

        if not suspension:
            return await interaction.followup.send(
                "⛔ Aucune mise à pied temporaire enregistrée pour cet agent.",
                ephemeral=True
            )

        role_id = ROLES.get("suspension")
        role = interaction.guild.get_role(role_id) if role_id else None

        roles_to_restore = []

        for saved_role_id in suspension.get("role_ids", []):
            saved_role = interaction.guild.get_role(int(saved_role_id))

            if (
                saved_role is not None
                and not saved_role.managed
                and saved_role < interaction.guild.me.top_role
                and saved_role not in membre.roles
            ):
                roles_to_restore.append(saved_role)

        try:
            if role and role in membre.roles:
                await membre.remove_roles(
                    role,
                    reason=f"Fin de mise à pied par {interaction.user}"
                )

            if roles_to_restore:
                await membre.add_roles(
                    *roles_to_restore,
                    reason=f"Restauration des rôles par {interaction.user}"
                )

        except discord.Forbidden:
            return await interaction.followup.send(
                "⛔ Le bot ne possède pas les permissions nécessaires.",
                ephemeral=True
            )

        except discord.HTTPException:
            return await interaction.followup.send(
                "⛔ Une erreur Discord empêche la restauration des rôles.",
                ephemeral=True
            )

        suspension["active"] = False

        for sanction in db.get("sanctions", {}).get(str(membre.id), []):
            if str(sanction.get("id")) == str(
                suspension.get("sanction_id")
            ):
                sanction["active"] = False
                sanction["ended_at"] = discord.utils.utcnow().isoformat()

        add_history(
            db,
            "Fin manuelle de mise à pied",
            interaction.user,
            membre,
            f"Sanction #{suspension.get('sanction_id')}"
        )

        save_db(db)

        await interaction.followup.send(
            f"✅ Mise à pied terminée pour {membre.mention}.\n"
            "Les rôles enregistrés ont été restaurés.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "Fin de mise à pied",
            f"**Agent :** {membre.mention}\n"
            f"**Auteur :** {interaction.user.mention}",
            discord.Color.green()
        )

    # ======================================================
    # BLACKLIST
    # ======================================================

    @app_commands.command(
        name="blacklist",
        description="Ajouter un agent à la blacklist."
    )
    @app_commands.describe(
        membre="Agent concerné",
        motif="Motif de la blacklist"
    )
    @app_commands.guild_only()
    async def blacklist(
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
                "⛔ Le motif doit contenir entre 1 et 1000 caractères.",
                ephemeral=True
            )

        if membre.get_role(ROLES.get("blacklist", 0)):
            return await interaction.followup.send(
                "⚠️ Cet agent est déjà blacklisté.",
                ephemeral=True
            )

        await self.add_sanction(
            interaction,
            membre,
            "Blacklist",
            motif,
            "blacklist"
        )

    @app_commands.command(
        name="unblacklist",
        description="Retirer un agent de la blacklist."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def unblacklist(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        if not await self.check_manager(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if not await self.check_target(interaction, membre):
            return

        role_id = ROLES.get("blacklist")
        role = interaction.guild.get_role(role_id) if role_id else None

        if role is None:
            return await interaction.followup.send(
                "⛔ Le rôle blacklist est introuvable.",
                ephemeral=True
            )

        if role not in membre.roles:
            return await interaction.followup.send(
                "⚠️ Cet agent n'est pas blacklisté.",
                ephemeral=True
            )

        try:
            await membre.remove_roles(
                role,
                reason=f"Retrait blacklist par {interaction.user}"
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "⛔ Le bot ne possède pas les permissions nécessaires.",
                ephemeral=True
            )
        except discord.HTTPException:
            return await interaction.followup.send(
                "⛔ Une erreur Discord empêche le retrait du rôle.",
                ephemeral=True
            )

        add_history(
            self.bot.db,
            "Retrait blacklist",
            interaction.user,
            membre
        )

        save_db(self.bot.db)

        await interaction.followup.send(
            f"✅ {membre.mention} a été retiré de la blacklist.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "Retrait de blacklist",
            f"**Agent :** {membre.mention}\n"
            f"**Auteur :** {interaction.user.mention}",
            discord.Color.green()
        )

    # ======================================================
    # CONSULTATION DES SANCTIONS
    # ======================================================

    @app_commands.command(
        name="sanctions",
        description="Consulter le dossier disciplinaire d'un agent."
    )
    @app_commands.describe(membre="Agent concerné")
    @app_commands.guild_only()
    async def sanctions(
        self,
        interaction: discord.Interaction,
        membre: discord.Member
    ):

        rows = self.bot.db.get(
            "sanctions", {}
        ).get(str(membre.id), [])

        if not rows:
            return await interaction.response.send_message(
                "✅ Aucune sanction enregistrée.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="📁 Dossier disciplinaire",
            description=f"Agent : {membre.mention}",
            color=discord.Color.dark_red()
        )

        for sanction in rows[-10:]:
            status = (
                "🟢 Active"
                if sanction.get("active")
                else "⚪ Annulée ou terminée"
            )

            embed.add_field(
                name=f"#{sanction.get('id')} — {sanction.get('type')}",
                value=(
                    f"**Motif :** {sanction.get('reason', 'Non renseigné')}\n"
                    f"**Statut :** {status}"
                )[:1024],
                inline=False
            )

        embed.set_footer(
            text="Police Nationale • Dossier disciplinaire"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # ANNULATION D'UNE SANCTION
    # ======================================================

    @app_commands.command(
        name="annuler_sanction",
        description="Annuler une sanction à partir de son identifiant."
    )
    @app_commands.describe(
        identifiant="Identifiant de la sanction, sans le #"
    )
    @app_commands.guild_only()
    async def annuler_sanction(
        self,
        interaction: discord.Interaction,
        identifiant: str
    ):

        if not await self.check_manager(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        sanctions = self.bot.db.setdefault("sanctions", {})

        for user_id, rows in sanctions.items():

            for sanction in rows:

                if (
                    str(sanction.get("id")) == str(identifiant)
                    and sanction.get("active")
                ):

                    try:
                        target = interaction.guild.get_member(int(user_id))

                        if target is None:
                            target = await interaction.guild.fetch_member(
                                int(user_id)
                            )

                    except (discord.NotFound, discord.HTTPException, ValueError):
                        return await interaction.followup.send(
                            "⚠️ Le membre concerné est introuvable sur le serveur.",
                            ephemeral=True
                        )

                    if not await self.check_target(interaction, target):
                        return

                    sanction["active"] = False

                    add_history(
                        self.bot.db,
                        "Sanction annulée",
                        interaction.user,
                        target,
                        f"Sanction #{identifiant}"
                    )

                    save_db(self.bot.db)

                    await interaction.followup.send(
                        f"✅ La sanction `#{identifiant}` de "
                        f"{target.mention} est maintenant annulée.\n"
                        "Le rôle associé doit être retiré séparément si nécessaire.",
                        ephemeral=True
                    )

                    await send_log(
                        self.bot,
                        "Sanction annulée",
                        (
                            f"**Sanction :** #{identifiant}\n"
                            f"**Agent :** {target.mention}\n"
                            f"**Auteur :** {interaction.user.mention}"
                        ),
                        discord.Color.green()
                    )

                    return

        await interaction.followup.send(
            "⛔ Sanction active introuvable.",
            ephemeral=True
        )


async def setup(bot):
    await bot.add_cog(Sanctions(bot))
