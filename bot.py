import discord
from discord.ext import commands, tasks
from discord import app_commands
import asyncio
import os
import sys
from dotenv import load_dotenv
load_dotenv(dotenv_path=r"C:\Users\asus\Downloads\files\.env")
 
load_dotenv()
 
TOKEN = "MTUyMjIxOTEwODUxNzU0ODA4Mg.GLTN0e.ie_kFLCkZFICIoVc0hnWt2L-FId9NiI9L29f5U"
 
intents = discord.Intents.default()
intents.message_content = True
 
bot = commands.Bot(command_prefix="!", intents=intents)
target_channels: dict[int, int] = {}
 
@bot.event
async def on_ready():
    print(f"  Logged in as {bot.user} (ID: {bot.user.id})")
    print("─────────────────────────────────────")
    await bot.tree.sync()  # global sync (backup)
    for guild in bot.guilds:
        await bot.tree.sync(guild=guild)
        print(f"✅ Slash commands synced to {guild.name}")
    reconnect_loop.start()
 
 
@bot.event
async def on_voice_state_update(member, before, after):
    """Detect when the bot itself gets disconnected and auto-rejoin."""
    if member != bot.user:
        return
 
    if before.channel and not after.channel:
        guild_id = before.channel.guild.id
        channel_id = target_channels.get(guild_id)
 
        if channel_id:
            await asyncio.sleep(5)
            channel = bot.get_channel(channel_id)
            if channel:
                try:
                    await channel.connect(self_deaf=True)
                    await channel.guild.change_voice_state(channel=channel, self_deaf=True)
                    print(f"  Auto-rejoined #{channel.name} in {channel.guild.name}")
                except Exception as e:
                    print(f"   Failed to auto-rejoin: {e}")
 
 
# ──────────────────────────────────────────────
#  Background task — heartbeat reconnect
# ──────────────────────────────────────────────
 
@tasks.loop(seconds=30)
async def reconnect_loop():
    for guild_id, channel_id in list(target_channels.items()):
        channel = bot.get_channel(channel_id)
        if channel is None:
            continue
 
        guild = channel.guild
        vc = guild.voice_client
 
        if vc is None or not vc.is_connected():
            try:
                await channel.connect(self_deaf=True)
                await guild.change_voice_state(channel=channel, self_deaf=True)
                print(f"  Reconnected to #{channel.name} in {guild.name}")
            except Exception as e:
                print(f"   Reconnect failed for {guild.name}: {e}")
 
 
@reconnect_loop.before_loop
async def before_reconnect():
    await bot.wait_until_ready()
 
 
# ──────────────────────────────────────────────
#  Slash Commands
# ──────────────────────────────────────────────
 
@bot.tree.command(name="afk", description="Join your voice channel and stay 24/7")
async def afk(interaction: discord.Interaction, channel: discord.VoiceChannel = None):
    if channel is None:
        if interaction.user.voice and interaction.user.voice.channel:
            channel = interaction.user.voice.channel
        else:
            return await interaction.response.send_message(
                " You're not in a voice channel!\nJoin one first or use `/afk <channel name>`",
                ephemeral=True
            )
 
    guild = interaction.guild
    voice_client = guild.voice_client
 
    if voice_client:
        await voice_client.move_to(channel)
    else:
        await channel.connect(self_deaf=True)
    await guild.change_voice_state(channel=channel, self_deaf=True)
 
    target_channels[guild.id] = channel.id
    await interaction.response.send_message(
        f" Joined **{channel.name}** — I'll stay here 24/7.\nUse `/stop` to remove me."
    )
 
 
@bot.tree.command(name="stop", description="Disconnect the bot from voice channel")
async def stop(interaction: discord.Interaction):
    guild = interaction.guild
    if guild.voice_client:
        channel_name = guild.voice_client.channel.name
        await guild.voice_client.disconnect()
        target_channels.pop(guild.id, None)
        await interaction.response.send_message(f" Left **{channel_name}**.")
    else:
        await interaction.response.send_message(
            " I'm not in any voice channel right now.", ephemeral=True
        )
 
 
@bot.tree.command(name="status", description="Check where the bot is currently connected")
async def status(interaction: discord.Interaction):
    channel_id = target_channels.get(interaction.guild.id)
    if channel_id:
        channel = bot.get_channel(channel_id)
        vc = interaction.guild.voice_client
        connected = " Connected" if vc and vc.is_connected() else " Disconnected (will reconnect)"
        name = channel.name if channel else "Unknown"
        await interaction.response.send_message(f" Target channel: **{name}** — {connected}")
    else:
        await interaction.response.send_message(" No target channel set. Use `/afk` to start.")
 
 
@bot.tree.command(name="afkhelp", description="Show all available commands")
async def afk_help(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎙️ AFK Bot Commands",
        color=discord.Color.blurple()
    )
    embed.add_field(name="`/afk [channel]`", value="Join a voice channel and stay 24/7", inline=False)
    embed.add_field(name="`/stop`",          value="Disconnect and stop auto-reconnecting", inline=False)
    embed.add_field(name="`/status`",        value="Check current connection status", inline=False)
    embed.add_field(name="`/afkhelp`",       value="Show this help message", inline=False)
    await interaction.response.send_message(embed=embed)
 
 
@bot.tree.command(name="restart", description="Restart the bot (admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def restart(interaction: discord.Interaction):
    await interaction.response.send_message(" Restarting bot...")
    os.execv(sys.executable, ['python'] + sys.argv)
 
 
# ──────────────────────────────────────────────
#  Run
# ──────────────────────────────────────────────
 
if not TOKEN:
    raise ValueError("DISCORD_TOKEN is missing! Make sure your .env file exists and has the token.")
 
bot.run(TOKEN)
