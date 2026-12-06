
import discord
from discord import app_commands
from discord.ext import commands

from config import GUILD_ID


class General(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # ======================================================
    # CENTRE D'AIDE
    # ======================================================

    def create_help_embeds(self):

        embed1 = discord.Embed(
            title="🇫🇷 POLICE NATIONALE",
            description=(
                "**CENTRE D'AIDE OFFICIEL**\n"
                "Retrouve ici les commandes disponibles du bot.\n\n"
                "**Utilisation :** toutes les commandes commencent par `/`.\n"
                "**Exemple :** `/info membre:@Agent`"
            ),
            color=discord.Color.from_rgb(20, 45, 85)
        )

        embed1.add_field(
            name="🌐・Commandes générales",
            value=(
                "`/help` — Afficher le centre d'aide\n"
                "`/ping` — Vérifier la latence\n"
                "`/userinfo` — Informations d'un membre\n"
                "`/botinfo` — Informations du bot"
            ),
            inline=False
        )

        embed1.add_field(
            name="👮・Personnel et dossiers",
            value=(
                "`/fiche` — Afficher une fiche agent\n"
                "`/dossier` — Consulter un dossier\n"
                "`/note` — Ajouter une note\n"
                "`/notes` — Consulter les notes\n"
                "`/historique` — Consulter l'historique\n"
                "`/effectifs` — Afficher les effectifs\n"
                "`/grade` — Consulter un grade\n"
                "`/promotion` — Promouvoir un agent\n"
                "`/retrogradation` — Rétrograder un agent"
            ),
            inline=False
        )

        embed1.add_field(
            name="📋・Fiches et matricules",
            value=(
                "`/org` — Créer une fiche agent\n"
                "`/info` — Consulter une fiche individuelle\n"
                "`/valider` — Valider une fiche\n"
                "`/refuser` — Refuser une fiche\n"
                "`/config_matri` — Actualiser le registre\n"
                "`/forcer_matricule` — Attribuer ou modifier un matricule\n"
                "`/retirer_matricule` — Retirer un matricule"
            ),
            inline=False
        )

        embed1.add_field(
            name="⚖️・Sanctions",
            value=(
                "`/avertissement` — Donner un avertissement\n"
                "`/avertissements` — Consulter les avertissements\n"
                "`/mise_a_pied` — Prononcer une mise à pied\n"
                "`/fin_mise_a_pied` — Terminer une mise à pied\n"
                "`/blacklist` — Ajouter à la blacklist\n"
                "`/unblacklist` — Retirer de la blacklist\n"
                "`/sanctions` — Consulter les sanctions\n"
                "`/annuler_sanction` — Annuler une sanction"
            ),
            inline=False
        )

        embed1.set_footer(
            text="Police Nationale • Centre d'aide • Page 1/2"
        )

        # ==================================================
        # PAGE 2
        # ==================================================

        embed2 = discord.Embed(
            title="🇫🇷 POLICE NATIONALE",
            description="**CENTRE D'AIDE — COMMUNICATION ET ADMINISTRATION**",
            color=discord.Color.from_rgb(20, 45, 85)
        )

        embed2.add_field(
            name="📅・Absences",
            value=(
                "`/absence` — Déclarer une absence\n"
                "`/absences` — Consulter les absences\n"
                "`/valider_absence` — Valider une absence\n"
                "`/refuser_absence` — Refuser une absence\n"
                "`/fin_absence` — Clôturer une absence"
            ),
            inline=False
        )

        embed2.add_field(
            name="📢・Communication",
            value=(
                "`/annonce` — Publier une annonce officielle\n"
                "`/sondage` — Créer un sondage\n"
                "`/suggestion` — Déposer une suggestion\n"
                "`/suggestions` — Consulter les suggestions\n"
                "`/rapport` — Transmettre un rapport\n"
                "`/plainte` — Déposer une plainte\n"
                "`/message_prive` — Envoyer un message officiel"
            ),
            inline=False
        )

        embed2.add_field(
            name="🛠️・Administration",
            value=(
                "`/purge` — Supprimer des messages\n"
                "`/slowmode` — Régler le mode lent\n"
                "`/lock` — Verrouiller un salon\n"
                "`/unlock` — Déverrouiller un salon\n"
                "`/backup` — Créer une sauvegarde\n"
                "`/maintenance` — Gérer la maintenance\n"
                "`/logs` — Consulter les journaux\n"
                "`/statistiques` — Afficher les statistiques"
            ),
            inline=False
        )

        embed2.add_field(
            name="📄・Mandats",
            value=(
                "`/mandat` — Déposer une demande de mandat\n"
                "Les responsables autorisés peuvent accepter ou refuser "
                "les demandes."
            ),
            inline=False
        )

        embed2.add_field(
            name="🔐・Permissions et sécurité",
            value=(
                "Les commandes sensibles sont réservées aux responsables "
                "autorisés.\n"
                "Les opérations administratives et disciplinaires "
                "respectent la hiérarchie des grades.\n"
                "Les actions importantes sont enregistrées dans l'historique."
            ),
            inline=False
        )

        embed2.set_footer(
            text="Police Nationale • Centre d'aide • Page 2/2"
        )

        return embed1, embed2

    # ======================================================
    # /HELP
    # ======================================================

    @app_commands.command(
        name="help",
        description="Afficher le centre d'aide du bot."
    )
    @app_commands.guild_only()
    async def help_cmd(self, interaction: discord.Interaction):

        embeds = self.create_help_embeds()

        await interaction.response.send_message(
            embeds=list(embeds),
            ephemeral=True
        )

    # ======================================================
    # /PING
    # ======================================================

    @app_commands.command(
        name="ping",
        description="Vérifier la latence du bot."
    )
    @app_commands.guild_only()
    async def ping(self, interaction: discord.Interaction):

        latency = round(self.bot.latency * 1000)

        if latency < 100:
            color = discord.Color.green()
            status = "Excellente"
        elif latency < 200:
            color = discord.Color.gold()
            status = "Correcte"
        else:
            color = discord.Color.orange()
            status = "Élevée"

        embed = discord.Embed(
            title="🏓 Connexion du bot",
            description=(
                f"**Latence :** {latency} ms\n"
                f"**Qualité :** {status}"
            ),
            color=color,
            timestamp=discord.utils.utcnow()
        )

        embed.set_footer(
            text="Police Nationale • Diagnostic système"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # /USERINFO
    # ======================================================

    @app_commands.command(
        name="userinfo",
        description="Afficher les informations d'un membre."
    )
    @app_commands.describe(
        membre="Membre à consulter (toi-même par défaut)"
    )
    @app_commands.guild_only()
    async def userinfo(
        self,
        interaction: discord.Interaction,
        membre: discord.Member = None
    ):

        member = membre or interaction.user

        roles = [
            role.mention
            for role in member.roles
            if role != interaction.guild.default_role
        ]

        roles_text = ", ".join(roles) if roles else "Aucun"

        embed = discord.Embed(
            title="👤 Informations du membre",
            description=member.mention,
            color=discord.Color.blurple(),
            timestamp=discord.utils.utcnow()
        )

        embed.set_thumbnail(
            url=member.display_avatar.url
        )

        embed.add_field(
            name="Identifiant Discord",
            value=f"`{member.id}`",
            inline=True
        )

        embed.add_field(
            name="Compte créé",
            value=discord.utils.format_dt(
                member.created_at,
                "D"
            ),
            inline=True
        )

        embed.add_field(
            name="Arrivée sur le serveur",
            value=(
                discord.utils.format_dt(member.joined_at, "D")
                if member.joined_at
                else "Inconnue"
            ),
            inline=False
        )

        embed.add_field(
            name=f"Rôles ({len(roles)})",
            value=roles_text[:1024],
            inline=False
        )

        embed.set_footer(
            text="Police Nationale • Informations Discord"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================================
    # /BOTINFO
    # ======================================================

    @app_commands.command(
        name="botinfo",
        description="Afficher les informations du bot."
    )
    @app_commands.guild_only()
    async def botinfo(self, interaction: discord.Interaction):

        embed = discord.Embed(
            title="🤖 Police Nationale Bot",
            description=(
                "Système officiel de gestion du serveur "
                "de la Police Nationale."
            ),
            color=discord.Color.from_rgb(20, 45, 85),
            timestamp=discord.utils.utcnow()
        )

        embed.add_field(
            name="Serveur",
            value=f"`{GUILD_ID}`",
            inline=True
        )

        embed.add_field(
            name="Version Discord.py",
            value=f"`{discord.__version__}`",
            inline=True
        )

        embed.add_field(
            name="Commandes",
            value="🟢 Commandes slash activées",
            inline=False
        )

        embed.add_field(
            name="État",
            value="🟢 Fonctionnement actif",
            inline=False
        )

        embed.set_footer(
            text="Police Nationale • Système informatique"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )


async def setup(bot):
    await bot.add_cog(General(bot))
