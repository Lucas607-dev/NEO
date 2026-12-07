
import discord
from discord import app_commands
from discord.ext import commands

from config import CHANNELS, MANDATE_APPROVER_ROLE_KEYS
from utils.storage import save_db, next_id, add_history
from utils.helpers import (
    has_any_role,
    send_log,
    can_manage_target,
    is_super_admin,
)


def can_approve(member):
    """Vérifie si le membre peut traiter les mandats."""
    return (
        is_super_admin(member)
        or has_any_role(member, MANDATE_APPROVER_ROLE_KEYS)
    )


class MandateView(discord.ui.View):

    def __init__(self, bot, disabled=False):
        super().__init__(timeout=None)
        self.bot = bot

        for child in self.children:
            child.disabled = disabled

    async def decide(self, interaction, accepted):

        if interaction.guild is None:
            return await interaction.response.send_message(
                "Cette action est uniquement disponible sur le serveur.",
                ephemeral=True
            )

        if not can_approve(interaction.user):
            return await interaction.response.send_message(
                "⛔ Tu n'es pas autorisé à traiter les mandats.",
                ephemeral=True
            )

        db = self.bot.db
        db.setdefault("mandates", {})

        mandate_id = None
        row = None

        for mid, candidate in db["mandates"].items():
            if str(candidate.get("message_id")) == str(interaction.message.id):
                mandate_id = mid
                row = candidate
                break

        if row is None:
            return await interaction.response.send_message(
                "❌ Cette demande est introuvable dans la base de données.",
                ephemeral=True
            )

        if row.get("status") != "En attente":
            return await interaction.response.send_message(
                "⚠️ Cette demande a déjà été traitée.",
                ephemeral=True
            )

        requester_id = int(row.get("requester", 0))

        # Un demandeur ne peut jamais traiter son propre mandat,
        # même s'il est super-administrateur.
        if interaction.user.id == requester_id:
            return await interaction.response.send_message(
                "⛔ Tu ne peux pas accepter ou refuser ton propre mandat.",
                ephemeral=True
            )

        requester = interaction.guild.get_member(requester_id)

        if requester is None:
            try:
                requester = await interaction.guild.fetch_member(requester_id)
            except discord.NotFound:
                return await interaction.response.send_message(
                    "❌ Le demandeur ne fait plus partie du serveur.",
                    ephemeral=True
                )
            except discord.Forbidden:
                return await interaction.response.send_message(
                    "❌ Je ne peux pas vérifier le demandeur.",
                    ephemeral=True
                )
            except discord.HTTPException:
                return await interaction.response.send_message(
                    "❌ Impossible de retrouver le demandeur.",
                    ephemeral=True
                )

        # Les super-administrateurs peuvent traiter les mandats
        # sans être bloqués par la hiérarchie.
        # Les autres validateurs doivent respecter la hiérarchie.
        if not is_super_admin(interaction.user):
            if not can_manage_target(interaction.user, requester):
                return await interaction.response.send_message(
                    "⛔ **Hiérarchie insuffisante.**\n"
                    "Tu ne peux pas traiter le mandat d'un membre "
                    "de grade égal ou supérieur au tien.",
                    ephemeral=True
                )

        status = "Accepté" if accepted else "Refusé"
        now = discord.utils.utcnow()

        row["status"] = status
        row["decision_by"] = str(interaction.user)
        row["decision_by_id"] = str(interaction.user.id)
        row["decision_at"] = now.isoformat()

        add_history(
            db,
            f"Mandat {status.lower()}",
            interaction.user,
            requester,
            f"Demande #{mandate_id}"
        )

        save_db(db)

        embed = (
            interaction.message.embeds[0]
            if interaction.message.embeds
            else discord.Embed(
                title=f"Demande de mandat #{mandate_id}"
            )
        )

        embed.color = (
            discord.Color.green()
            if accepted
            else discord.Color.red()
        )

        # Mettre à jour le champ Statut au lieu de le dupliquer.
        status_index = next(
            (
                index
                for index, field in enumerate(embed.fields)
                if field.name == "Statut"
            ),
            None
        )

        if status_index is not None:
            embed.set_field_at(
                status_index,
                name="Statut",
                value=f"**{'🟢' if accepted else '🔴'} {status}**",
                inline=False
            )
        else:
            embed.add_field(
                name="Statut",
                value=f"**{status}**",
                inline=False
            )

        embed.add_field(
            name="Décision prise par",
            value=interaction.user.mention,
            inline=False
        )

        embed.add_field(
            name="Date de décision",
            value=discord.utils.format_dt(now, "F"),
            inline=False
        )

        # Une vue désactivée dédiée évite de désactiver les boutons
        # des autres mandats après un redémarrage du bot.
        disabled_view = MandateView(self.bot, disabled=True)

        await interaction.response.edit_message(
            embed=embed,
            view=disabled_view
        )

        await send_log(
            self.bot,
            f"Mandat {status.lower()}",
            f"**Demande :** #{mandate_id}\n"
            f"**Demandeur :** {requester.mention}\n"
            f"**Décision :** {status}\n"
            f"**Décision par :** {interaction.user.mention}"
        )

    @discord.ui.button(
        label="Accepter",
        style=discord.ButtonStyle.success,
        emoji="✅",
        custom_id="mandates:accept"
    )
    async def accept(self, interaction, button):
        await self.decide(interaction, True)

    @discord.ui.button(
        label="Refuser",
        style=discord.ButtonStyle.danger,
        emoji="❌",
        custom_id="mandates:reject"
    )
    async def reject(self, interaction, button):
        await self.decide(interaction, False)


class Mandates(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.bot.db.setdefault("mandates", {})

    # ======================================================
    # /MANDAT
    # ======================================================

    @app_commands.command(
        name="mandat",
        description="Déposer une demande de mandat."
    )
    @app_commands.describe(
        objet="Objet et motif de la demande",
        lieu="Lieu RP concerné par la demande",
        personne="Personne concernée par la demande (ou aucune)"
    )
    @app_commands.guild_only()
    async def mandat(
        self,
        interaction: discord.Interaction,
        objet: str,
        lieu: str,
        personne: str
    ):

        if interaction.guild is None:
            return await interaction.response.send_message(
                "Cette commande doit être utilisée sur le serveur.",
                ephemeral=True
            )

        objet = objet.strip()
        lieu = lieu.strip()
        personne = personne.strip()

        if not objet or not lieu or not personne:
            return await interaction.response.send_message(
                "❌ Tous les champs doivent être remplis.",
                ephemeral=True
            )

        if (
            len(objet) > 1000
            or len(lieu) > 1000
            or len(personne) > 1000
        ):
            return await interaction.response.send_message(
                "❌ Chaque champ est limité à 1000 caractères.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        channel_id = CHANNELS.get("mandates")

        if not channel_id:
            return await interaction.followup.send(
                "❌ Le salon des mandats n'est pas configuré dans config.py.",
                ephemeral=True
            )

        channel = self.bot.get_channel(int(channel_id))

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(int(channel_id))
            except discord.HTTPException:
                return await interaction.followup.send(
                    "❌ Impossible de retrouver le salon des mandats.",
                    ephemeral=True
                )

        if not isinstance(channel, discord.TextChannel):
            return await interaction.followup.send(
                "❌ Le salon configuré pour les mandats "
                "n'est pas un salon textuel.",
                ephemeral=True
            )

        db = self.bot.db
        db.setdefault("mandates", {})

        mandate_id = str(next_id(db, "mandate"))

        db["mandates"][mandate_id] = {
            "requester": str(interaction.user.id),
            "object": objet,
            "location": lieu,
            "subject": personne,
            "status": "En attente",
            "created_at": discord.utils.utcnow().isoformat(),
            "message_id": None,
            "channel_id": str(channel.id)
        }

        save_db(db)

        embed = discord.Embed(
            title=f"📄 Demande de mandat #{mandate_id}",
            description="Une nouvelle demande nécessite une décision.",
            color=discord.Color.orange(),
            timestamp=discord.utils.utcnow()
        )

        embed.add_field(
            name="Demandeur",
            value=interaction.user.mention,
            inline=False
        )

        embed.add_field(
            name="Objet du mandat",
            value=objet,
            inline=False
        )

        embed.add_field(
            name="Lieu de la perquisition",
            value=lieu,
            inline=False
        )

        embed.add_field(
            name="Personne concernée",
            value=personne,
            inline=False
        )

        embed.add_field(
            name="Statut",
            value="🟠 En attente",
            inline=False
        )

        embed.set_footer(
            text="Police Nationale • Gestion des mandats"
        )

        view = MandateView(self.bot)

        try:
            message = await channel.send(
                embed=embed,
                view=view,
                allowed_mentions=discord.AllowedMentions.none()
            )

        except discord.HTTPException as error:
            print(f"[MANDATS] Erreur de publication : {error!r}")

            db["mandates"][mandate_id]["status"] = (
                "Erreur de publication"
            )
            save_db(db)

            return await interaction.followup.send(
                "❌ Impossible de publier la demande dans le salon des mandats.",
                ephemeral=True
            )

        db["mandates"][mandate_id]["message_id"] = str(message.id)
        save_db(db)

        await interaction.followup.send(
            f"✅ Ta demande de mandat **#{mandate_id}** a été transmise "
            f"dans {channel.mention}.\n"
            "Elle est maintenant en attente de décision.",
            ephemeral=True
        )

        await send_log(
            self.bot,
            "Nouvelle demande de mandat",
            f"**Demande :** #{mandate_id}\n"
            f"**Demandeur :** {interaction.user.mention}"
        )


async def setup(bot):
    await bot.add_cog(Mandates(bot))

    # Réenregistrement des boutons persistants après redémarrage.
    bot.add_view(MandateView(bot))
