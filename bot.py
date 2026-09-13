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
 
# Per-guild locks so on_voice_state_update and reconnect_loop can never
# both try to connect() at the same time (this was the main source of nothing
# the "bot rejoins on its own" behavior).
reconnect_locks: dict[int, asyncio.Lock] = {}
 
 
def get_lock(guild_id: int) -> asyncio.Lock:
    if guild_id not in reconnect_locks:
        reconnect_locks[guild_id] = asyncio.Lock()
    return reconnect_locks[guild_id]
 
 
async def safe_connect(channel: discord.VoiceChannel):
    """Connect only if there truly is no active voice client for this guild."""
    guild = channel.guild
    lock = get_lock(guild.id)
 
    async with lock:
        vc = guild.voice_client
        # Only (re)connect if we have NO voice client at all.
        # A momentary is_connected() == False during a gateway hiccup is
        # normal and discord.py resumes it automatically — forcing a fresh
        # connect() in that window is what causes phantom rejoins.
        if vc is not None and vc.is_connected():
            return
 
        if vc is not None and not vc.is_connected():
            try:
                await vc.disconnect(force=True)
            except Exception:
                pass
 
        try:
            await channel.connect(self_deaf=True, reconnect=True)
            print(f" Connected to #{channel.name} in {guild.name}")
        except discord.ClientException as e:
            # Already connecting / connected — safe to ignore, avoids duplicate joins
            print(f" Skipped connect for {guild.name}: {e}")
        except Exception as e:
            print(f" Failed to connect in {guild.name}: {e}")
 
 
@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print("─────────────────────────────────────")
    await bot.tree.sync()  # global sync (backup)
    for guild in bot.guilds:
        await bot.tree.sync(guild=guild)
        print(f" Slash commands synced to {guild.name}")
    if not reconnect_loop.is_running():
        reconnect_loop.start()
 
 
@bot.event
async def on_voice_state_update(member, before, after):
    """Detect when the bot itself gets fully disconnected and auto-rejoin."""
    if member != bot.user:
        return
 
    # Only react to a real, full disconnect (had a channel, now has none).
    if before.channel and not after.channel:
        guild_id = before.channel.guild.id
        channel_id = target_channels.get(guild_id)
        if not channel_id:
            return
 
        await asyncio.sleep(5)
        channel = bot.get_channel(channel_id)
        if channel:
            await safe_connect(channel)
 
 
@tasks.loop(seconds=30)
async def reconnect_loop():
    for guild_id, channel_id in list(target_channels.items()):
        channel = bot.get_channel(channel_id)
        if channel is None:
            continue
 
        guild = channel.guild
        vc = guild.voice_client
 
        # Only step in if the voice client is completely gone.
        # Do NOT treat a transient is_connected()==False as a disconnect —
        # discord.py resumes those on its own, and forcing a reconnect here
        # is what caused the bot to appear to randomly rejoin.
        if vc is None:
            await safe_connect(channel)
 
 
@reconnect_loop.before_loop
async def before_reconnect():
    await bot.wait_until_ready()
 
 
# ──────────────────────────────────────────────
#  Slash Commands
# ──────────────────────────────────────────────
 
@bot.tree.command(name="afkstart", description="Join your voice channel and stay 24/7")
async def afk(interaction: discord.Interaction, channel: discord.VoiceChannel = None):
    if channel is None:
        if interaction.user.voice and interaction.user.voice.channel:
            channel = interaction.user.voice.channel
        else:
            return await interaction.response.send_message(
                "You're not in a voice channel!\nJoin one first or use `/afk <channel name>`",
                ephemeral=True
            )
 
    guild = interaction.guild
    voice_client = guild.voice_client
 
    try:
        if voice_client:
            await voice_client.move_to(channel)
        else:
            await channel.connect(self_deaf=True, reconnect=True)
    except Exception as e:
        return await interaction.response.send_message(
            f" Couldn't join **{channel.name}**: {e}", ephemeral=True
        )
 
    target_channels[guild.id] = channel.id
    await interaction.response.send_message(
        f"Joined **{channel.name}** — I'll stay here 24/7.\nUse `/stop` to remove me."
    )
 
 
@bot.tree.command(name="afkstop", description="Disconnect the bot from voice channel")
async def stop(interaction: discord.Interaction):
    guild = interaction.guild
    target_channels.pop(guild.id, None)
    if guild.voice_client:
        channel_name = guild.voice_client.channel.name
        await guild.voice_client.disconnect(force=True)
        await interaction.response.send_message(f"Left **{channel_name}**.")
    else:
        await interaction.response.send_message(
            "I'm not in any voice channel right now.", ephemeral=True
        )
 
 
@bot.tree.command(name="afkstatus", description="Check where the bot is currently connected")
async def status(interaction: discord.Interaction):
    channel_id = target_channels.get(interaction.guild.id)
    if channel_id:
        channel = bot.get_channel(channel_id)
        vc = interaction.guild.voice_client
        connected = "Connected" if vc and vc.is_connected() else "Disconnected (will reconnect)"
        name = channel.name if channel else "Unknown"
        await interaction.response.send_message(f"Target channel: **{name}** — {connected}")
    else:
        await interaction.response.send_message("No target channel set. Use `/afk` to start.")
 
 
@bot.tree.command(name="afkhelp", description="Show all available commands")
async def afk_help(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎙️ AFK Bot Commands",
        color=discord.Color.blurple()
    )
    embed.add_field(name="`/afkstart [channel]`", value="Join a voice channel and stay 24/7", inline=False)
    embed.add_field(name="`/afkstop`",          value="Disconnect and stop auto-reconnecting", inline=False)
    embed.add_field(name="`/afkstatus`",        value="Check current connection status", inline=False)
    embed.add_field(name="`/afkrestart`",       value="Restart the afk bot (Administrator)", inline=False)
    embed.add_field(name="`/afkhelp`",       value="Show this help message", inline=False)
    await interaction.response.send_message(embed=embed)
 
 
@bot.tree.command(name="afkrestart", description="Restart the bot (admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def restart(interaction: discord.Interaction):
    await interaction.response.send_message("Restarting bot...")
    os.execv(sys.executable, ['python'] + sys.argv)
 
 
@restart.error
async def restart_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message(
            "You need administrator permissions to use this.", ephemeral=True
        )
 
 
# ──────────────────────────────────────────────
#  Run
# ──────────────────────────────────────────────
 
if not TOKEN:
    raise ValueError("DISCORD_TOKEN is missing! Make sure your .env file exists and has the token.")
 
bot.run(TOKEN)
 
