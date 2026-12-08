import ast
import operator
import re

import discord
from discord import app_commands
from discord.ext import commands

from config import GRADE_PRIORITY
from utils.helpers import can_manage_target, get_grade, send_log


# ==========================================================
# CALCULATRICE SÉCURISÉE
# ==========================================================

_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_calculate(expression: str):
    """Effectue un calcul sans utiliser eval()."""

    if len(expression) > 80:
        raise ValueError("Expression trop longue.")

    tree = ast.parse(expression, mode="eval")

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)

        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value

        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
            left = visit(node.left)
            right = visit(node.right)

            if isinstance(node.op, ast.Pow) and abs(right) > 8:
                raise ValueError("Exposant trop grand.")

            result = _ALLOWED_OPERATORS[type(node.op)](left, right)

            if abs(result) > 10**15:
                raise ValueError("Résultat trop grand.")

            return result

        if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
            return _ALLOWED_OPERATORS[type(node.op)](visit(node.operand))

        raise ValueError("Expression non autorisée.")

    result = visit(tree)

    if isinstance(result, float) and not (-float("inf") < result < float("inf")):
        raise ValueError("Résultat invalide.")

    return result


# ==========================================================
# COG TOOLS
# ==========================================================

class Tools(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.bot.db.setdefault("agent_profiles", {})
        self.bot.db.setdefault("matricules", {})

    # ======================================================
    # VÉRIFICATIONS
    # ======================================================

    async def require_guild_member(self, interaction):
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Cette commande est utilisable uniquement sur le serveur.",
                ephemeral=True,
            )
            return False

        return True

    async def check_moderation_target(self, interaction, target):

        actor = interaction.user
        guild = interaction.guild
        me = guild.me

        if target.id == actor.id:
            await interaction.response.send_message(
                "⛔ Tu ne peux pas effectuer cette action sur toi-même.",
                ephemeral=True,
            )
            return False

        if me is None or target.id == me.id:
            await interaction.response.send_message(
                "⛔ Je ne peux pas effectuer cette action sur ce membre.",
                ephemeral=True,
            )
            return False

        if target.top_role >= me.top_role:
            await interaction.response.send_message(
                "⛔ Mon rôle est trop bas pour gérer ce membre.",
                ephemeral=True,
            )
            return False

        if not can_manage_target(actor, target):
            await interaction.response.send_message(
                "⛔ Hiérarchie insuffisante : tu ne peux pas gérer cet agent.",
                ephemeral=True,
            )
            return False

        if target.top_role >= actor.top_role and actor.id != guild.owner_id:
            await interaction.response.send_message(
                "⛔ Tu ne peux pas gérer un membre ayant un rôle égal ou supérieur au tien.",
                ephemeral=True,
            )
            return False

        return True

    def find_agent_by_matricule(self, matricule):

        profiles = self.bot.db.get("agent_profiles", {})
        legacy = self.bot.db.get("matricules", {})

        for user_id, profile in profiles.items():

            if not isinstance(profile, dict):
                continue

            if (
                str(profile.get("matricule", "")).upper() == matricule
                and profile.get("status") == "Validée"
            ):
                return str(user_id), profile

        for user_id, entry in legacy.items():

            if not isinstance(entry, dict):
                continue

            if str(entry.get("matricule", "")).upper() == matricule:
                return str(user_id), entry

        return None, None

    # ======================================================
    # MODÉRATION DISCORD
    # ======================================================

    @app_commands.command(name="ban", description="Bannir un membre du serveur.")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    async def ban(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        raison: str = "Aucun motif précisé",
    ):

        if not await self.require_guild_member(interaction):
            return

        if not interaction.user.guild_permissions.ban_members:
            return await interaction.response.send_message(
                "⛔ Tu as besoin de la permission Bannir des membres.",
                ephemeral=True,
            )

        if not await self.check_moderation_target(interaction, membre):
            return

        try:
            await membre.ban(
                reason=f"{raison} | Par {interaction.user} ({interaction.user.id})"
            )

        except discord.Forbidden:
            return await interaction.response.send_message(
                "⛔ Je ne possède pas les permissions nécessaires.",
                ephemeral=True,
            )

        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Le bannissement a échoué.",
                ephemeral=True,
            )

        await interaction.response.send_message(
            f"🔨 **{membre}** a été banni.\n**Motif :** {raison}",
            ephemeral=True,
        )

        await send_log(
            self.bot,
            "🔨 Bannissement Discord",
            f"**Membre :** {membre.mention} (`{membre.id}`)\n"
            f"**Modérateur :** {interaction.user.mention}\n"
            f"**Motif :** {raison}",
            discord.Color.red(),
        )

    @app_commands.command(name="kick", description="Expulser un membre du serveur.")
    @app_commands.guild_only()
    @app_commands.default_permissions(kick_members=True)
    async def kick(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        raison: str = "Aucun motif précisé",
    ):

        if not await self.require_guild_member(interaction):
            return

        if not interaction.user.guild_permissions.kick_members:
            return await interaction.response.send_message(
                "⛔ Tu as besoin de la permission Expulser des membres.",
                ephemeral=True,
            )

        if not await self.check_moderation_target(interaction, membre):
            return

        try:
            await membre.kick(
                reason=f"{raison} | Par {interaction.user} ({interaction.user.id})"
            )

        except discord.Forbidden:
            return await interaction.response.send_message(
                "⛔ Je ne possède pas les permissions nécessaires.",
                ephemeral=True,
            )

        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ L'expulsion a échoué.",
                ephemeral=True,
            )

        await interaction.response.send_message(
            f"👢 **{membre}** a été expulsé.\n**Motif :** {raison}",
            ephemeral=True,
        )

        await send_log(
            self.bot,
            "👢 Expulsion Discord",
            f"**Membre :** {membre}\n"
            f"**Modérateur :** {interaction.user.mention}\n"
            f"**Motif :** {raison}",
            discord.Color.orange(),
        )

    @app_commands.command(
        name="unban",
        description="Débannir un utilisateur avec son identifiant Discord.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    async def unban(
        self,
        interaction: discord.Interaction,
        identifiant: str,
        raison: str = "Aucun motif précisé",
    ):

        if not await self.require_guild_member(interaction):
            return

        if not interaction.user.guild_permissions.ban_members:
            return await interaction.response.send_message(
                "⛔ Tu as besoin de la permission Bannir des membres.",
                ephemeral=True,
            )

        if not identifiant.isdigit() or not 17 <= len(identifiant) <= 20:
            return await interaction.response.send_message(
                "⛔ Identifiant Discord invalide.",
                ephemeral=True,
            )

        try:
            ban_entry = await interaction.guild.fetch_ban(
                discord.Object(id=int(identifiant))
            )

        except discord.NotFound:
            return await interaction.response.send_message(
                "ℹ️ Cet utilisateur n'est pas banni.",
                ephemeral=True,
            )

        except discord.Forbidden:
            return await interaction.response.send_message(
                "⛔ Je ne peux pas consulter les bannissements.",
                ephemeral=True,
            )

        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Impossible de consulter les bannissements.",
                ephemeral=True,
            )

        try:
            await interaction.guild.unban(
                ban_entry.user,
                reason=f"{raison} | Par {interaction.user} ({interaction.user.id})",
            )

        except discord.Forbidden:
            return await interaction.response.send_message(
                "⛔ Je ne peux pas débannir cet utilisateur.",
                ephemeral=True,
            )

        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Le débannissement a échoué.",
                ephemeral=True,
            )

        await interaction.response.send_message(
            f"✅ **{ban_entry.user}** a été débanni.",
            ephemeral=True,
        )

        await send_log(
            self.bot,
            "♻️ Débannissement Discord",
            f"**Utilisateur :** {ban_entry.user} (`{ban_entry.user.id}`)\n"
            f"**Modérateur :** {interaction.user.mention}\n"
            f"**Motif :** {raison}",
            discord.Color.green(),
        )

    # ======================================================
    # INFORMATIONS DISCORD
    # ======================================================

    @app_commands.command(name="avatar", description="Afficher l'avatar d'un membre.")
    @app_commands.guild_only()
    async def avatar(
        self,
        interaction: discord.Interaction,
        membre: discord.Member = None,
    ):

        membre = membre or interaction.user

        embed = discord.Embed(
            title=f"Avatar de {membre.display_name}",
            color=discord.Color.blurple(),
        )

        embed.set_image(url=membre.display_avatar.with_size(1024).url)

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @app_commands.command(
        name="serverinfo",
        description="Afficher les informations du serveur.",
    )
    @app_commands.guild_only()
    async def serverinfo(self, interaction: discord.Interaction):

        guild = interaction.guild

        embed = discord.Embed(
            title=f"📊 {guild.name}",
            color=discord.Color.from_rgb(20, 45, 85),
            timestamp=discord.utils.utcnow(),
        )

        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        embed.add_field(name="Identifiant", value=f"`{guild.id}`", inline=True)
        embed.add_field(
            name="Membres",
            value=str(guild.member_count or "Inconnu"),
            inline=True,
        )
        embed.add_field(name="Salons", value=str(len(guild.channels)), inline=True)
        embed.add_field(name="Rôles", value=str(len(guild.roles)), inline=True)

        embed.add_field(
            name="Création",
            value=discord.utils.format_dt(guild.created_at, "D"),
            inline=True,
        )

        embed.add_field(
            name="Propriétaire",
            value=guild.owner.mention if guild.owner else "Inconnu",
            inline=True,
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @app_commands.command(
        name="roleinfo",
        description="Afficher les informations d'un rôle.",
    )
    @app_commands.guild_only()
    async def roleinfo(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
    ):

        permissions = [
            name.replace("_", " ").title()
            for name, enabled in role.permissions
            if enabled
        ]

        embed = discord.Embed(
            title=f"🎭 Rôle : {role.name}",
            color=role.color if role.color.value else discord.Color.blurple(),
        )

        embed.add_field(name="Identifiant", value=f"`{role.id}`", inline=True)
        embed.add_field(name="Membres", value=str(len(role.members)), inline=True)
        embed.add_field(name="Position", value=str(role.position), inline=True)

        embed.add_field(
            name="Mentionnable",
            value="Oui" if role.mentionable else "Non",
            inline=True,
        )

        embed.add_field(
            name="Permissions activées",
            value=", ".join(permissions)[:1024] if permissions else "Aucune",
            inline=False,
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @app_commands.command(
        name="emojis",
        description="Afficher les emojis personnalisés du serveur.",
    )
    @app_commands.guild_only()
    async def emojis(self, interaction: discord.Interaction):

        emojis = interaction.guild.emojis

        if not emojis:
            return await interaction.response.send_message(
                "Ce serveur ne possède aucun emoji personnalisé.",
                ephemeral=True,
            )

        lines = [
            f"{emoji}  `:{emoji.name}:`"
            for emoji in emojis[:40]
        ]

        embed = discord.Embed(
            title=f"😀 Emojis du serveur ({len(emojis)})",
            description="\n".join(lines)[:4000],
            color=discord.Color.blurple(),
        )

        if len(emojis) > 40:
            embed.set_footer(text="Affichage limité aux 40 premiers emojis.")

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ======================================================
    # OUTILS
    # ======================================================

    @app_commands.command(
        name="calcul",
        description="Effectuer un calcul mathématique simple.",
    )
    @app_commands.guild_only()
    async def calcul(
        self,
        interaction: discord.Interaction,
        expression: str,
    ):

        try:
            result = safe_calculate(expression)

        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
            return await interaction.response.send_message(
                "⛔ Expression invalide. Utilise uniquement les nombres et "
                "les opérateurs +, -, *, /, //, % et **.",
                ephemeral=True,
            )

        await interaction.response.send_message(
            f"🧮 **Calcul**\n`{expression}` = **{result:,}**".replace(",", " "),
            ephemeral=True,
        )

    @app_commands.command(
        name="gradeinfo",
        description="Consulter la hiérarchie officielle des grades.",
    )
    @app_commands.guild_only()
    async def gradeinfo(self, interaction: discord.Interaction):

        lines = [
            f"**{index}.** {grade}"
            for index, (grade, _key) in enumerate(GRADE_PRIORITY, start=1)
        ]

        embed = discord.Embed(
            title="🎖️ Hiérarchie des grades",
            description="\n".join(lines),
            color=discord.Color.from_rgb(20, 45, 85),
        )

        embed.set_footer(text="Police Nationale • Hiérarchie configurée")

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ======================================================
    # COMMANDES POLICE NATIONALE
    # ======================================================

    @app_commands.command(
        name="matricule",
        description="Retrouver un agent à partir de son matricule.",
    )
    @app_commands.guild_only()
    async def matricule(
        self,
        interaction: discord.Interaction,
        numero: str,
    ):

        numero = numero.upper().replace(" ", "")

        if not re.fullmatch(r"PN-(?:0[0-9]|[1-9][0-9]?|100)", numero):
            return await interaction.response.send_message(
                "⛔ Format invalide. Exemple attendu : `PN-04`.",
                ephemeral=True,
            )

        user_id, profile = self.find_agent_by_matricule(numero)

        if not user_id or not profile:
            return await interaction.response.send_message(
                f"ℹ️ Aucun agent validé trouvé avec le matricule **{numero}**.",
                ephemeral=True,
            )

        member = interaction.guild.get_member(int(user_id))

        embed = discord.Embed(
            title=f"🪪 Fiche matricule — {numero}",
            color=discord.Color.from_rgb(20, 45, 85),
        )

        embed.add_field(
            name="Agent Discord",
            value=member.mention if member else f"Utilisateur `{user_id}` (absent du serveur)",
            inline=False,
        )

        embed.add_field(
            name="Nom RP",
            value=str(profile.get("rp_name", "Non renseigné"))[:256],
            inline=True,
        )

        embed.add_field(
            name="Grade enregistré",
            value=str(profile.get("grade", "Non renseigné"))[:256],
            inline=True,
        )

        embed.add_field(
            name="Identifiant Roblox",
            value=str(profile.get("roblox", "Non renseigné"))[:256],
            inline=False,
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @app_commands.command(
        name="verifier-agent",
        description="Vérifier le statut de la fiche d'un agent.",
    )
    @app_commands.guild_only()
    async def verifier_agent(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
    ):

        profile = self.bot.db.get("agent_profiles", {}).get(str(membre.id))
        legacy = self.bot.db.get("matricules", {}).get(str(membre.id), {})

        if isinstance(profile, dict) and profile.get("status") == "Validée":

            matricule = profile.get("matricule", "Non renseigné")
            grade = profile.get("grade", get_grade(membre))
            status = "✅ Fiche validée"

        elif isinstance(legacy, dict) and legacy.get("matricule"):

            matricule = legacy.get("matricule")
            grade = get_grade(membre)
            status = "ℹ️ Matricule historique trouvé"

        else:

            matricule = "Aucun"
            grade = get_grade(membre)
            status = "❌ Aucune fiche validée"

        embed = discord.Embed(
            title="🔎 Vérification d'un agent",
            description=f"**Membre :** {membre.mention}\n**Statut :** {status}",
            color=(
                discord.Color.green()
                if status.startswith("✅")
                else discord.Color.orange()
            ),
        )

        embed.add_field(
            name="Matricule",
            value=f"`{matricule}`",
            inline=True,
        )

        embed.add_field(
            name="Grade Discord",
            value=grade,
            inline=True,
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(Tools(bot))