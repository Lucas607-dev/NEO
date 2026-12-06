
import discord
from discord import app_commands
from discord.ext import commands

from config import CHANNELS, MANAGEMENT_ROLE_KEYS
from utils.storage import save_db, next_id, add_history
from utils.helpers import (
    send_log,
    is_super_admin,
    has_any_role,
)


class Recruitment(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # ======================================================
    # OUTILS
    # ======================================================

    def get_database(self):
        db = self.bot.db
        db.setdefault("settings", {})
        db.setdefault("candidatures", {})
        return db

    def can_manage_recruitment(self, member):
        return (
            is_super_admin(member)
            or has_any_role(member, MANAGEMENT_ROLE_KEYS)
        )

    async def check_manager(self, interaction):
        if not self.can_manage_recruitment(interaction.user):
            await interaction.response.send_message(
                "⛔ Tu n'as pas l'autorisation de gérer les recrutements.",
                ephemeral=True
            )
            return False

        return True

    async def notify_candidate(self, guild, user_id, message):
        """Envoie une notification privée au candidat."""

        try:
            member = guild.get_member(int(user_id))

            if member is None:
                member = await self.bot.fetch_user(int(user_id))

            await member.send(message)
            return True

        except (discord.Forbidden, discord.HTTPException, ValueError):
            return False

    async def get_recruitment_channel(self):
        channel_id = CHANNELS.get("recruitment")

        if not channel_id:
            return None

        channel = self.bot.get_channel(channel_id)

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                return None

        return channel

    # ======================================================
    # OUVERTURE / FERMETURE DES RECRUTEMENTS
    # ======================================================

    @app_commands.command(
        name="recrutement",
        description="Consulter ou modifier l'état des recrutements."
    )
    @app_commands.describe(
        etat="Choisir ouvrir ou fermer. Laisser vide pour consulter."
    )
    @app_commands.choices(
        etat=[
            app_commands.Choice(name="Ouvrir", value="ouvrir"),
            app_commands.Choice(name="Fermer", value="fermer"),
        ]
    )
    @app_commands.guild_only()
    async def recrutement(
        self,
        interaction: discord.Interaction,
        etat: app_commands.Choice[str] = None
    ):

        db = self.get_database()
        settings = db["settings"]

        if etat is None:
            opened = settings.get("recruitment_open", True)

            embed = discord.Embed(
                title="📝 État des recrutements",
                description=(
                    "🟢 **Les recrutements sont ouverts.**"
                    if opened
                    else "🔴 **Les recrutements sont fermés.**"
                ),
                color=(
                    discord.Color.green()
                    if opened
                    else discord.Color.red()
                )
            )

            return await interaction.response.send_message(
                embed=embed,
                ephemeral=True
            )

        if not await self.check_manager(interaction):
            return

        opened = etat.value == "ouvrir"

        settings["recruitment_open"] = opened
        save_db(db)

        embed = discord.Embed(
            title="📝 Recrutements modifiés",
            description=(
                "🟢 Les candidatures sont maintenant ouvertes."
                if opened
                else "🔴 Les candidatures sont maintenant fermées."
            ),
            color=(
                discord.Color.green()
                if opened
                else discord.Color.red()
            )
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📝 Modification des recrutements",
            (
                f"**État :** {'Ouvert' if opened else 'Fermé'}\n"
                f"**Responsable :** {interaction.user.mention}"
            )
        )

    # ======================================================
    # DÉPÔT D'UNE CANDIDATURE
    # ======================================================

    @app_commands.command(
        name="candidature",
        description="Déposer une candidature à la Police Nationale."
    )
    @app_commands.describe(
        motivation="Explique pourquoi tu souhaites rejoindre la PN."
    )
    @app_commands.guild_only()
    async def candidature(
        self,
        interaction: discord.Interaction,
        motivation: str
    ):

        db = self.get_database()

        if not db["settings"].get("recruitment_open", True):
            return await interaction.response.send_message(
                "🔴 Les recrutements sont actuellement fermés.",
                ephemeral=True
            )

        motivation = motivation.strip()

        if len(motivation) < 20:
            return await interaction.response.send_message(
                "⚠️ Ta motivation doit contenir au moins 20 caractères.",
                ephemeral=True
            )

        if len(motivation) > 3000:
            return await interaction.response.send_message(
                "⚠️ Ta motivation ne peut pas dépasser 3000 caractères.",
                ephemeral=True
            )

        for row in db["candidatures"].values():
            if (
                str(row.get("user")) == str(interaction.user.id)
                and row.get("status") == "En attente"
            ):
                return await interaction.response.send_message(
                    "⚠️ Tu as déjà une candidature en attente.",
                    ephemeral=True
                )

        cid = str(next_id(db, "candidature"))

        db["candidatures"][cid] = {
            "user": str(interaction.user.id),
            "username": str(interaction.user),
            "motivation": motivation,
            "status": "En attente",
            "created_at": discord.utils.utcnow().isoformat(),
        }

        save_db(db)

        channel = await self.get_recruitment_channel()

        if channel:
            embed = discord.Embed(
                title=f"📨 Nouvelle candidature — #{cid}",
                description=motivation,
                color=discord.Color.blue(),
                timestamp=discord.utils.utcnow()
            )

            embed.add_field(
                name="Candidat",
                value=f"{interaction.user.mention}\n`{interaction.user.id}`",
                inline=True
            )

            embed.add_field(
                name="Statut",
                value="🟠 En attente",
                inline=True
            )

            embed.set_thumbnail(
                url=interaction.user.display_avatar.url
            )

            embed.set_footer(
                text="Police Nationale • Service recrutement"
            )

            try:
                await channel.send(embed=embed)
            except discord.HTTPException:
                pass

        await interaction.response.send_message(
            f"✅ Ta candidature a été envoyée.\n"
            f"Identifiant : `#{cid}`",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📨 Nouvelle candidature",
            (
                f"**Candidat :** {interaction.user.mention}\n"
                f"**Identifiant :** #{cid}"
            )
        )

    # ======================================================
    # LISTE DES CANDIDATURES
    # ======================================================

    @app_commands.command(
        name="candidatures",
        description="Afficher les candidatures en attente."
    )
    @app_commands.guild_only()
    async def candidatures(self, interaction: discord.Interaction):

        if not await self.check_manager(interaction):
            return

        db = self.get_database()

        rows = [
            (key, value)
            for key, value in db["candidatures"].items()
            if value.get("status") == "En attente"
        ]

        if not rows:
            return await interaction.response.send_message(
                "📭 Aucune candidature en attente.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="📨 Candidatures en attente",
            description=f"**{len(rows)} candidature(s)** à examiner.",
            color=discord.Color.blue()
        )

        for cid, row in rows[:20]:
            embed.add_field(
                name=f"Candidature #{cid}",
                value=(
                    f"**Candidat :** <@{row['user']}>\n"
                    f"**Identifiant :** `{cid}`"
                ),
                inline=True
            )

        embed.set_footer(
            text="Utilise /accepter_candidature ou /refuser_candidature"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # ACCEPTATION
    # ======================================================

    @app_commands.command(
        name="accepter_candidature",
        description="Accepter une candidature."
    )
    @app_commands.describe(
        identifiant="Identifiant de la candidature."
    )
    @app_commands.guild_only()
    async def accepter_candidature(
        self,
        interaction: discord.Interaction,
        identifiant: str
    ):

        if not await self.check_manager(interaction):
            return

        db = self.get_database()
        row = db["candidatures"].get(identifiant)

        if not row:
            return await interaction.response.send_message(
                "⛔ Candidature introuvable.",
                ephemeral=True
            )

        if row.get("status") != "En attente":
            return await interaction.response.send_message(
                "⚠️ Cette candidature a déjà été traitée.",
                ephemeral=True
            )

        row["status"] = "Acceptée"
        row["processed_by"] = str(interaction.user)
        row["processed_at"] = discord.utils.utcnow().isoformat()

        add_history(
            db,
            "Candidature acceptée",
            interaction.user,
            row["user"],
            f"Candidature #{identifiant}"
        )

        save_db(db)

        notified = await self.notify_candidate(
            interaction.guild,
            row["user"],
            (
                "✅ **Bonne nouvelle !**\n\n"
                "Ta candidature à la Police Nationale a été acceptée.\n"
                "Contacte un responsable pour connaître la suite de la procédure."
            )
        )

        await interaction.response.send_message(
            f"✅ Candidature `#{identifiant}` acceptée.\n"
            f"Notification privée : {'envoyée' if notified else 'non envoyée'}.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "✅ Candidature acceptée",
            (
                f"**Candidat :** <@{row['user']}>\n"
                f"**Responsable :** {interaction.user.mention}\n"
                f"**Identifiant :** #{identifiant}"
            ),
            discord.Color.green()
        )

    # ======================================================
    # REFUS
    # ======================================================

    @app_commands.command(
        name="refuser_candidature",
        description="Refuser une candidature."
    )
    @app_commands.describe(
        identifiant="Identifiant de la candidature.",
        motif="Motif du refus."
    )
    @app_commands.guild_only()
    async def refuser_candidature(
        self,
        interaction: discord.Interaction,
        identifiant: str,
        motif: str
    ):

        if not await self.check_manager(interaction):
            return

        motif = motif.strip()

        if not motif:
            return await interaction.response.send_message(
                "⛔ Le motif du refus ne peut pas être vide.",
                ephemeral=True
            )

        if len(motif) > 1000:
            return await interaction.response.send_message(
                "⛔ Le motif est trop long (1000 caractères maximum).",
                ephemeral=True
            )

        db = self.get_database()
        row = db["candidatures"].get(identifiant)

        if not row:
            return await interaction.response.send_message(
                "⛔ Candidature introuvable.",
                ephemeral=True
            )

        if row.get("status") != "En attente":
            return await interaction.response.send_message(
                "⚠️ Cette candidature a déjà été traitée.",
                ephemeral=True
            )

        row["status"] = "Refusée"
        row["reason"] = motif
        row["processed_by"] = str(interaction.user)
        row["processed_at"] = discord.utils.utcnow().isoformat()

        add_history(
            db,
            "Candidature refusée",
            interaction.user,
            row["user"],
            f"Candidature #{identifiant} — {motif}"
        )

        save_db(db)

        notified = await self.notify_candidate(
            interaction.guild,
            row["user"],
            (
                "📨 **Réponse à ta candidature**\n\n"
                "Nous sommes désolés de t'informer que ta candidature "
                "à la Police Nationale n'a pas été retenue.\n\n"
                f"**Motif :** {motif}"
            )
        )

        await interaction.response.send_message(
            f"❌ Candidature `#{identifiant}` refusée.\n"
            f"Notification privée : {'envoyée' if notified else 'non envoyée'}.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "❌ Candidature refusée",
            (
                f"**Candidat :** <@{row['user']}>\n"
                f"**Responsable :** {interaction.user.mention}\n"
                f"**Identifiant :** #{identifiant}\n"
                f"**Motif :** {motif}"
            ),
            discord.Color.red()
        )

    # ======================================================
    # ENTRETIENS
    # ======================================================

    @app_commands.command(
        name="entretien",
        description="Convoquer un candidat à un entretien."
    )
    @app_commands.describe(
        membre="Candidat concerné.",
        date="Date et horaire de l'entretien."
    )
    @app_commands.guild_only()
    async def entretien(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        date: str
    ):

        if not await self.check_manager(interaction):
            return

        date = date.strip()

        if not date or len(date) > 200:
            return await interaction.response.send_message(
                "⚠️ La date ou les informations sont invalides.",
                ephemeral=True
            )

        notified = await self.notify_candidate(
            interaction.guild,
            membre.id,
            (
                "📅 **Convocation à un entretien**\n\n"
                "Tu es convoqué à un entretien de recrutement "
                "pour la Police Nationale.\n\n"
                f"**Date et horaire :** {date}\n"
                f"**Responsable :** {interaction.user}"
            )
        )

        await interaction.response.send_message(
            f"📅 Entretien programmé pour {membre.mention}.\n"
            f"Notification privée : {'envoyée' if notified else 'non envoyée'}.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📅 Entretien programmé",
            (
                f"**Candidat :** {membre.mention}\n"
                f"**Date :** {date}\n"
                f"**Responsable :** {interaction.user.mention}"
            )
        )


async def setup(bot):
    await bot.add_cog(Recruitment(bot))
