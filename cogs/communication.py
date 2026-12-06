
import discord
from discord import app_commands
from discord.ext import commands

from config import CHANNELS, MANAGEMENT_ROLE_KEYS
from utils.storage import save_db, next_id, add_history
from utils.helpers import (
    has_any_role,
    is_super_admin,
    send_log,
)


class Communication(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # ======================================================
    # PERMISSIONS
    # ======================================================

    def is_manager(self, member):
        return (
            is_super_admin(member)
            or has_any_role(member, MANAGEMENT_ROLE_KEYS)
        )

    async def require_manager(self, interaction):
        if self.is_manager(interaction.user):
            return True

        await interaction.response.send_message(
            "⛔ Cette commande est réservée aux responsables.",
            ephemeral=True
        )
        return False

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

        if isinstance(channel, discord.TextChannel):
            return channel

        return None

    async def send_report(self, interaction, title, description, color):
        channel = await self.get_channel("reports")

        if channel is None:
            await interaction.followup.send(
                "⚠️ Le salon des rapports est introuvable.",
                ephemeral=True
            )
            return False

        embed = discord.Embed(
            title=title,
            description=description,
            color=color,
            timestamp=discord.utils.utcnow()
        )

        embed.set_footer(
            text=f"Transmis par {interaction.user}",
            icon_url=interaction.user.display_avatar.url
        )

        try:
            await channel.send(embed=embed)
            return True

        except discord.HTTPException:
            await interaction.followup.send(
                "⚠️ Impossible de transmettre le message.",
                ephemeral=True
            )
            return False

    # ======================================================
    # ANNONCES OFFICIELLES
    # ======================================================

    @app_commands.command(
        name="annonce",
        description="Publier une annonce officielle de la Police Nationale."
    )
    @app_commands.describe(
        texte="Contenu de l'annonce officielle"
    )
    @app_commands.guild_only()
    async def annonce(
        self,
        interaction: discord.Interaction,
        texte: str
    ):

        if not await self.require_manager(interaction):
            return

        texte = texte.strip()

        if not texte:
            return await interaction.response.send_message(
                "⚠️ Le texte de l'annonce est vide.",
                ephemeral=True
            )

        if len(texte) > 4000:
            return await interaction.response.send_message(
                "⚠️ Une annonce ne peut pas dépasser 4000 caractères.",
                ephemeral=True
            )

        channel = await self.get_channel("announcements")

        if channel is None:
            return await interaction.response.send_message(
                "⚠️ Le salon des annonces est introuvable.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        embed = discord.Embed(
            title="📢 Annonce officielle",
            description=texte,
            color=discord.Color.blue(),
            timestamp=discord.utils.utcnow()
        )

        embed.set_author(
            name="Police Nationale",
            icon_url=(
                interaction.guild.icon.url
                if interaction.guild.icon else None
            )
        )

        embed.set_footer(
            text=f"Publié par {interaction.user.display_name}"
        )

        try:
            await channel.send(embed=embed)

        except discord.HTTPException:
            return await interaction.followup.send(
                "⚠️ Discord n'a pas pu publier l'annonce.",
                ephemeral=True
            )

        await interaction.followup.send(
            "✅ Annonce officielle publiée.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📢 Annonce publiée",
            f"**Responsable :** {interaction.user.mention}\n"
            f"**Salon :** {channel.mention}"
        )

    # ======================================================
    # SONDAGES
    # ======================================================

    @app_commands.command(
        name="sondage",
        description="Créer un sondage avec les réactions Pour et Contre."
    )
    @app_commands.describe(
        question="Question du sondage"
    )
    @app_commands.guild_only()
    async def sondage(
        self,
        interaction: discord.Interaction,
        question: str
    ):

        question = question.strip()

        if not question:
            return await interaction.response.send_message(
                "⚠️ La question est vide.",
                ephemeral=True
            )

        if len(question) > 3000:
            return await interaction.response.send_message(
                "⚠️ La question est trop longue (3000 caractères maximum).",
                ephemeral=True
            )

        await interaction.response.defer()

        embed = discord.Embed(
            title="📊 Sondage",
            description=question,
            color=discord.Color.blurple(),
            timestamp=discord.utils.utcnow()
        )

        embed.add_field(
            name="Vote",
            value="👍 Pour\n👎 Contre",
            inline=False
        )

        embed.set_footer(
            text=f"Sondage lancé par {interaction.user.display_name}"
        )

        try:
            message = await interaction.channel.send(embed=embed)

            await message.add_reaction("👍")
            await message.add_reaction("👎")

        except discord.HTTPException:
            await interaction.followup.send(
                "⚠️ Le sondage a été publié, mais les réactions "
                "n'ont pas pu être ajoutées.",
                ephemeral=True
            )
            return

        await interaction.followup.send(
            "✅ Sondage publié.",
            ephemeral=True
        )

    # ======================================================
    # SUGGESTIONS
    # ======================================================

    @app_commands.command(
        name="suggestion",
        description="Déposer une suggestion pour la Police Nationale."
    )
    @app_commands.describe(
        texte="Contenu de ta suggestion"
    )
    @app_commands.guild_only()
    async def suggestion(
        self,
        interaction: discord.Interaction,
        texte: str
    ):

        texte = texte.strip()

        if not texte:
            return await interaction.response.send_message(
                "⚠️ Ta suggestion est vide.",
                ephemeral=True
            )

        if len(texte) > 3000:
            return await interaction.response.send_message(
                "⚠️ Ta suggestion est trop longue.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        db = self.bot.db
        db.setdefault("suggestions", {})

        suggestion_id = str(next_id(db, "suggestion"))

        db["suggestions"][suggestion_id] = {
            "author": str(interaction.user),
            "user_id": str(interaction.user.id),
            "text": texte,
            "status": "En attente",
            "created_at": discord.utils.utcnow().isoformat()
        }

        add_history(
            db,
            "Suggestion déposée",
            interaction.user,
            interaction.user,
            f"Suggestion #{suggestion_id}"
        )

        save_db(db)

        channel = await self.get_channel("suggestions")

        if channel:
            embed = discord.Embed(
                title=f"💡 Suggestion #{suggestion_id}",
                description=texte,
                color=discord.Color.gold(),
                timestamp=discord.utils.utcnow()
            )

            embed.add_field(
                name="Proposée par",
                value=interaction.user.mention,
                inline=True
            )

            embed.add_field(
                name="Statut",
                value="🟠 En attente",
                inline=True
            )

            embed.set_footer(
                text="Police Nationale • Suggestions"
            )

            try:
                await channel.send(embed=embed)

            except discord.HTTPException:
                await interaction.followup.send(
                    f"⚠️ Suggestion #{suggestion_id} enregistrée, "
                    "mais impossible de la publier dans le salon.",
                    ephemeral=True
                )
                return

        else:
            await interaction.followup.send(
                f"⚠️ Suggestion #{suggestion_id} enregistrée, "
                "mais le salon des suggestions est introuvable.",
                ephemeral=True
            )
            return

        await interaction.followup.send(
            f"✅ Suggestion enregistrée sous le numéro `#{suggestion_id}`.",
            ephemeral=True
        )

    # ======================================================
    # CONSULTATION DES SUGGESTIONS
    # ======================================================

    @app_commands.command(
        name="suggestions",
        description="Consulter les dernières suggestions enregistrées."
    )
    @app_commands.guild_only()
    async def suggestions(
        self,
        interaction: discord.Interaction
    ):

        db = self.bot.db
        suggestions = db.setdefault("suggestions", {})

        rows = list(suggestions.items())[-10:]

        if not rows:
            return await interaction.response.send_message(
                "📭 Aucune suggestion enregistrée.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="💡 Suggestions de la Police Nationale",
            color=discord.Color.gold()
        )

        for suggestion_id, suggestion in rows:
            texte = suggestion.get("text", "Aucun texte")
            statut = suggestion.get("status", "Inconnu")
            auteur_id = suggestion.get("user_id")

            auteur = (
                f"<@{auteur_id}>"
                if auteur_id else "Inconnu"
            )

            embed.add_field(
                name=f"Suggestion #{suggestion_id} — {statut}",
                value=f"**Auteur :** {auteur}\n{texte[:850]}",
                inline=False
            )

        embed.set_footer(
            text="Police Nationale • 10 dernières suggestions"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # RAPPORTS
    # ======================================================

    @app_commands.command(
        name="rapport",
        description="Transmettre un rapport au service compétent."
    )
    @app_commands.describe(
        texte="Contenu du rapport"
    )
    @app_commands.guild_only()
    async def rapport(
        self,
        interaction: discord.Interaction,
        texte: str
    ):

        texte = texte.strip()

        if not texte:
            return await interaction.response.send_message(
                "⚠️ Ton rapport est vide.",
                ephemeral=True
            )

        if len(texte) > 3000:
            return await interaction.response.send_message(
                "⚠️ Ton rapport est trop long.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        success = await self.send_report(
            interaction,
            "📝 Nouveau rapport",
            texte,
            discord.Color.blue()
        )

        if success:
            await interaction.followup.send(
                "✅ Ton rapport a été transmis.",
                ephemeral=True
            )

            await send_log(
                self.bot,
                "📝 Rapport transmis",
                f"**Auteur :** {interaction.user.mention}"
            )

    # ======================================================
    # PLAINTES
    # ======================================================

    @app_commands.command(
        name="plainte",
        description="Déposer une plainte concernant un membre."
    )
    @app_commands.describe(
        membre="Personne concernée par la plainte",
        motif="Motif détaillé de la plainte"
    )
    @app_commands.guild_only()
    async def plainte(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        motif: str
    ):

        if membre.bot:
            return await interaction.response.send_message(
                "⚠️ Tu ne peux pas déposer une plainte contre un bot.",
                ephemeral=True
            )

        if membre.id == interaction.user.id:
            return await interaction.response.send_message(
                "⚠️ Tu ne peux pas déposer une plainte contre toi-même.",
                ephemeral=True
            )

        motif = motif.strip()

        if not motif:
            return await interaction.response.send_message(
                "⚠️ Le motif est vide.",
                ephemeral=True
            )

        if len(motif) > 2500:
            return await interaction.response.send_message(
                "⚠️ Le motif est trop long.",
                ephemeral=True
            )

        description = (
            f"**Personne concernée :** {membre.mention}\n"
            f"**Identifiant :** `{membre.id}`\n\n"
            f"**Motif :**\n{motif}"
        )

        await interaction.response.defer(ephemeral=True)

        success = await self.send_report(
            interaction,
            "⚠️ Nouvelle plainte",
            description,
            discord.Color.orange()
        )

        if success:
            await interaction.followup.send(
                "✅ Ta plainte a été transmise au service compétent.",
                ephemeral=True
            )

            await send_log(
                self.bot,
                "⚠️ Plainte déposée",
                f"**Auteur :** {interaction.user.mention}\n"
                f"**Personne concernée :** {membre.mention}"
            )

    # ======================================================
    # MESSAGES PRIVÉS OFFICIELS
    # ======================================================

    @app_commands.command(
        name="message_prive",
        description="Envoyer un message officiel à un membre."
    )
    @app_commands.describe(
        membre="Destinataire du message",
        texte="Contenu du message"
    )
    @app_commands.guild_only()
    async def message_prive(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        texte: str
    ):

        if not await self.require_manager(interaction):
            return

        if membre.bot:
            return await interaction.response.send_message(
                "⚠️ Tu ne peux pas envoyer ce message à un bot.",
                ephemeral=True
            )

        if membre.id == interaction.user.id:
            return await interaction.response.send_message(
                "⚠️ Tu ne peux pas t'envoyer un message à toi-même.",
                ephemeral=True
            )

        texte = texte.strip()

        if not texte:
            return await interaction.response.send_message(
                "⚠️ Le message est vide.",
                ephemeral=True
            )

        if len(texte) > 1800:
            return await interaction.response.send_message(
                "⚠️ Le message est trop long (1800 caractères maximum).",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        embed = discord.Embed(
            title="📩 Message de la Police Nationale",
            description=texte,
            color=discord.Color.blue(),
            timestamp=discord.utils.utcnow()
        )

        embed.set_footer(
            text="Communication officielle"
        )

        try:
            await membre.send(embed=embed)

        except discord.Forbidden:
            return await interaction.followup.send(
                "⚠️ Impossible d'envoyer le MP : "
                "les messages privés du membre sont peut-être fermés.",
                ephemeral=True
            )

        except discord.HTTPException:
            return await interaction.followup.send(
                "⚠️ Une erreur Discord empêche l'envoi du message.",
                ephemeral=True
            )

        await interaction.followup.send(
            f"✅ Message privé envoyé à {membre.mention}.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "📩 Message privé envoyé",
            f"**Responsable :** {interaction.user.mention}\n"
            f"**Destinataire :** {membre.mention}"
        )


async def setup(bot):
    await bot.add_cog(Communication(bot))
