def compute_smart_member_stats(guild_id: int, member_id: int) -> Tuple[int, int, int, int, int, int, int, int, int, int, int]:
    msgs = chat_msg_counts.get((guild_id, member_id), 0)
    v_secs = voice_seconds_total.get((guild_id, member_id), 0)
    d_secs = voice_deafen_seconds.get((guild_id, member_id), 0)
    ud_secs = voice_undeafen_seconds.get((guild_id, member_id), 0)

    active_key = (guild_id, member_id)
    if active_key in voice_join_times:
        joined_at, was_deaf = voice_join_times[active_key]
        elapsed = max(0, int((discord.utils.utcnow() - joined_at).total_seconds()))
        v_secs += elapsed
        if was_deaf:
            d_secs += elapsed
        else:
            ud_secs += elapsed

    invites_cnt = invite_use_counts.get((guild_id, member_id), 0)
    inpublic_mins = v_secs // 60
    deafen_mins = d_secs // 60
    undeafen_mins = ud_secs // 60

    voice_ex = max(0, v_secs // 60)
    voice_lvl = max(1, (voice_ex // 300) + 1)
    voice_pct = max(8, min(100, int(((voice_ex % 300) / 300) * 100)))

    chat_ex = msgs * 25
    chat_lvl = max(1, (chat_ex // 250) + 1)
    chat_pct = max(8, min(100, int(((chat_ex % 250) / 250) * 100)))

    return (
        invites_cnt,
        inpublic_mins,
        deafen_mins,
        undeafen_mins,
        voice_lvl,
        voice_ex,
        voice_pct,
        chat_lvl,
        chat_ex,
        chat_pct,
        msgs,
    )


def get_current_thursday_info() -> Tuple[bool, str]:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        now_local = now_utc.astimezone(ZoneInfo("Africa/Khartoum"))
    except Exception:
        now_local = now_utc + datetime.timedelta(hours=2)
    return now_local.weekday() == 3, now_local.strftime("%Y-%m-%d")


@tasks.loop(minutes=30)
async def disappearance_radar_task() -> None:
    is_thursday, date_key = get_current_thursday_info()
    if not is_thursday:
        return

    now = discord.utils.utcnow()
    for guild in bot.guilds:
        target_channel: Optional[discord.TextChannel] = guild.system_channel
        if target_channel is None:
            for ch in guild.text_channels:
                if ch.permissions_for(guild.me).send_messages:
                    target_channel = ch
                    break
        if target_channel is None:
            continue

        candidates: List[Tuple[int, discord.Member, str]] = []
        for (gid, uid), msg_count in chat_msg_counts.items():
            if gid != guild.id or msg_count < 4:
                continue
            if (gid, uid) in radar_alerted_members:
                continue
            last_seen = last_seen_times.get((gid, uid))
            last_msg_info = last_message_records.get((gid, uid))
            if last_seen is None or last_msg_info is None:
                continue
            if (now - last_seen).total_seconds() / 3600.0 >= 24.0:
                member = guild.get_member(uid)
                if member is not None and not member.bot:
                    candidates.append((msg_count, member, last_msg_info[0]))

        if not candidates:
            continue

        candidates.sort(key=lambda item: item[0], reverse=True)
        _, missing_member, last_text = candidates[0]
        radar_alerted_members.add((guild.id, missing_member.id))

        snippet = last_text.strip().replace("\n", " ")
        if len(snippet) > 140:
            snippet = snippet[:137] + "..."

        await target_channel.send(
            f"رادار الخميس شغال يا {missing_member.mention}\n"
            f'اخر رسالة كتبتها في الشات كانت: "{snippet}"\n'
            f"وينك اختفيت يا زول؟ الشات مشتاق لتفاعلك وحضورك ({date_key})."
        )


@disappearance_radar_task.before_loop
async def before_radar_task() -> None:
    await bot.wait_until_ready()


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    if not disappearance_radar_task.is_running():
        disappearance_radar_task.start()


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    if message.guild is not None:
        gid = message.guild.id
        uid = message.author.id
        now = discord.utils.utcnow()

        chat_msg_counts[(gid, uid)] += 1
        last_seen_times[(gid, uid)] = now
        radar_alerted_members.discard((gid, uid))

        if message.content.strip():
            last_message_records[(gid, uid)] = (message.content.strip(), now, message.channel.id)
            if isinstance(message.channel, discord.TextChannel):
                recent_channel_activity[message.channel.id].append(
                    (uid, message.content.strip(), now, message.jump_url)
                )

    await bot.process_commands(message)


@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
    if member.bot:
        return

    key = (member.guild.id, member.id)
    now = discord.utils.utcnow()
    is_now_deaf = bool(after.self_deaf or after.deaf)

    if key in voice_join_times:
        joined_at, was_deaf = voice_join_times[key]
        elapsed = max(0, int((now - joined_at).total_seconds()))
        voice_seconds_total[key] += elapsed
        if was_deaf:
            voice_deafen_seconds[key] += elapsed
        else:
            voice_undeafen_seconds[key] += elapsed

    if after.channel is not None:
        voice_join_times[key] = (now, is_now_deaf)
        last_seen_times[key] = now
        radar_alerted_members.discard(key)
    else:
        voice_join_times.pop(key, None)
        last_seen_times[key] = now


@bot.command(name="فحص")
@commands.guild_only()
@is_high_staff_check()
async def check_command(ctx: commands.Context) -> None:
    guild = ctx.guild
    latency_ms = round(bot.latency * 1000)
    total_members = guild.member_count or len(guild.members)
    human_count = sum(1 for m in guild.members if not m.bot) if guild.members else None
    bot_count = sum(1 for m in guild.members if m.bot) if guild.members else None

    embed = discord.Embed(
        title="فحص حالة البوت والسيرفر",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="حالة البوت", value="متصل ويعمل", inline=True)
    embed.add_field(name="سرعة الاستجابة (Ping)", value=f"{latency_ms} ms", inline=True)
    embed.add_field(name="البادئة", value="-", inline=True)
    embed.add_field(name="اسم السيرفر", value=guild.name, inline=True)
    embed.add_field(name="إجمالي الأعضاء", value=str(total_members), inline=True)
    if human_count is not None and bot_count is not None:
        embed.add_field(name="البشر / البوتات", value=f"{human_count} بشر | {bot_count} بوت", inline=True)
    await ctx.send(embed=embed)


@bot.command(name="اعلان")
@commands.guild_only()
@is_high_staff_check()
async def announce_command(ctx: commands.Context, *, message: str) -> None:
    cleaned_message = message.strip()
    if not cleaned_message:
        await ctx.send("نص الإعلان فارغ.")
        return

    view = BroadcastConfirmationView(author_id=ctx.author.id, announcement_text=cleaned_message, timeout=120.0)
    preview_banner = await build_banner_attachment(ctx.guild)
    view.message = await ctx.send(
        content=f"معاينة الإعلان بواسطة {ctx.author.mention} (لديك 120 ثانية للتأكيد أو الإلغاء):\n\n{cleaned_message}",
        file=preview_banner,
        view=view,
    )


@bot.command(name="محكمة")
@commands.guild_only()
@is_high_staff_check()
async def court_command(
    ctx: commands.Context,
    defendant: Optional[discord.Member] = None,
    accuser: Optional[discord.Member] = None,
    *,
    reason: str = "مخالفة آداب الحديث في الشات",
) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("يجب فتح جلسة المحكمة داخل قناة نصية.")
        return
    if defendant is None or defendant.bot:
        await ctx.send("يرجى تحديد المتهم بمنشن صحيح.")
        return

    actual_accuser = accuser if (accuser is not None and not accuser.bot) else ctx.author
    excluded_ids = {defendant.id, actual_accuser.id, bot.user.id if bot.user else 0}
    panel = get_active_chat_candidates(ctx.channel, exclude_ids=excluded_ids, needed=3)
    if len(panel) < 3:
        await ctx.send("لا يوجد عدد كافٍ من الأعضاء المتفاعلين في الشات.")
        return

    global court_case_counter
    court_case_counter += 1
    case_id = court_case_counter

    judge_member, second_judge_member, lawyer_member = panel[0], panel[1], panel[2]
    court_embed = discord.Embed(
        title=f"جلسة محكمة وعدالة — قضية رقم #{case_id:04d}",
        description="تم فتح جلسة المحاكمة رسمياً وتعيين الأدوار من متفاعلي الشات.",
        color=discord.Color.dark_red(),
        timestamp=discord.utils.utcnow(),
    )
    court_embed.add_field(name="المتهم", value=defendant.mention, inline=True)
    court_embed.add_field(name="المدعي", value=actual_accuser.mention, inline=True)
    court_embed.add_field(name="الحاكم", value=judge_member.mention, inline=True)
    court_embed.add_field(name="القاضي", value=second_judge_member.mention, inline=True)
    court_embed.add_field(name="المحامي المدافع عن المتهم", value=lawyer_member.mention, inline=True)
    court_embed.add_field(name="سبب الجلسة", value=reason.strip() or "مخالفة في الشات", inline=False)

    view = TrialVoteView(
        case_id=case_id,
        guild_id=ctx.guild.id,
        channel_id=ctx.channel.id,
        admin_id=ctx.author.id,
        defendant=defendant,
        accuser=actual_accuser,
        judge=judge_member,
        lawyer=lawyer_member,
        charge_reason=reason.strip() or "مخالفة في الشات",
        case_archive=court_records,
    )
    view.message = await ctx.send(
        content=f"الحاكم: {judge_member.mention} | القاضي: {second_judge_member.mention} | المحامي: {lawyer_member.mention} | المتهم: {defendant.mention}",
        embed=court_embed,
        view=view,
    )


@bot.command(name="info")
@commands.guild_only()
@is_high_staff_check()
async def member_info_command(ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
    target = member if isinstance(member, discord.Member) else ctx.author
    stats = compute_smart_member_stats(ctx.guild.id, target.id)
    card_file = await generate_reference_style_card(
        member=target,
        invites_count=stats[0],
        inpublic_mins=stats[1],
        deafen_mins=stats[2],
        undeafen_mins=stats[3],
        voice_lvl=stats[4],
        voice_ex=stats[5],
        voice_pct=stats[6],
        chat_lvl=stats[7],
        chat_ex=stats[8],
        chat_pct=stats[9],
    )
    await ctx.send(content=f"{target.mention}", file=card_file)


@bot.command(name="مسح")
@commands.guild_only()
@is_high_staff_check()
async def clear_command(ctx: commands.Context, amount: int) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("هذا الأمر يعمل في القنوات النصية فقط.")
        return
    if amount < 1 or amount > 100:
        await ctx.send("حدد عدداً صحيحاً من 1 إلى 100.")
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    deleted = await ctx.channel.purge(limit=amount)
    notice = await ctx.send(f"تم حذف {len(deleted)} رسالة وتنظيف الشات.")
    await asyncio.sleep(4)
    try:
        await notice.delete()
    except discord.HTTPException:
        pass


async def get_jail_role_fast(guild: discord.Guild, jail_channel: discord.TextChannel) -> Optional[discord.Role]:
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)
    if jail_role is None:
        try:
            jail_role = await guild.create_role(name=JAIL_ROLE_NAME, reason="رول السجن لظهور قناة jail-chat فقط")
        except discord.Forbidden:
            return None

    if guild.id not in jail_prepared_guilds:
        jail_prepared_guilds.add(guild.id)

        async def _apply_overwrites(ch: discord.abc.GuildChannel) -> None:
            try:
                if ch.id == jail_channel.id:
                    await ch.set_permissions(jail_role, view_channel=True, send_messages=True, read_message_history=True, connect=False)
                else:
                    await ch.set_permissions(jail_role, view_channel=False, connect=False)
            except discord.Forbidden:
                pass

        await asyncio.gather(*(_apply_overwrites(ch) for ch in guild.channels))

    return jail_role


@bot.command(name="سجن")
@commands.guild_only()
@is_high_staff_check()
async def jail_command(ctx: commands.Context, member: discord.Member, *, reason: str = "مخالفة قوانين السيرفر") -> None:
    guild = ctx.guild
    jail_channel = discord.utils.get(guild.text_channels, name=JAIL_CHANNEL_NAME)
    if jail_channel is None:
        await ctx.send(f"لم يتم العثور على قناة باسم {JAIL_CHANNEL_NAME} في السيرفر.")
        return

    jail_role = await get_jail_role_fast(guild, jail_channel)
    if jail_role is None:
        await ctx.send("ليس لدى البوت صلاحية Manage Roles لإنشاء أو إدارة رول السجن.")
        return

    removable_roles = [
        r for r in member.roles
        if not r.is_default() and r.id != jail_role.id and r < guild.me.top_role
    ]
    key = (guild.id, member.id)
    if key not in jailed_saved_roles and removable_roles:
        jailed_saved_roles[key] = [r.id for r in removable_roles]

    try:
        tasks_to_run = []
        if removable_roles:
            tasks_to_run.append(member.remove_roles(*removable_roles, reason=f"سجن بواسطة {ctx.author}: {reason}"))
        if jail_role not in member.roles:
            tasks_to_run.append(member.add_roles(jail_role, reason=f"سجن بواسطة {ctx.author}: {reason}"))
        if tasks_to_run:
            await asyncio.gather(*tasks_to_run)
    except discord.Forbidden:
        await ctx.send("تعذر سحب أو إضافة الرولات. تأكد أن رول البوت أعلى من رولات العضو ولديه Manage Roles.")
        return

    await ctx.send(f"تم سجن {member.mention} وسحب رولاته ({len(removable_roles)} رول) ليظهر له شات {jail_channel.mention} فقط.")
    try:
        await jail_channel.send(content=f"{member.mention} تم سجنك بواسطة {ctx.author.mention}.\nالسبب: {reason}")
    except discord.Forbidden:
        pass


@bot.command(name="فك السجن")
@commands.guild_only()
@is_high_staff_check()
async def unjail_command(ctx: commands.Context, member: discord.Member) -> None:
    guild = ctx.guild
    key = (guild.id, member.id)
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)

    saved_ids = jailed_saved_roles.pop(key, [])
    valid_restored_roles = [
        role for rid in saved_ids
        if (role := guild.get_role(rid)) is not None and role < guild.me.top_role
    ]

    try:
        tasks_to_run = []
        if jail_role is not None and jail_role in member.roles:
            tasks_to_run.append(member.remove_roles(jail_role, reason=f"فك السجن بواسطة {ctx.author}"))
        if valid_restored_roles:
            tasks_to_run.append(member.add_roles(*valid_restored_roles, reason=f"إرجاع الرولات بعد فك السجن بواسطة {ctx.author}"))
        if tasks_to_run:
            await asyncio.gather(*tasks_to_run)
    except discord.Forbidden:
        await ctx.send("تعذر إرجاع الرولات أو إزالة رول السجن. تأكد من صلاحية Manage Roles وترتيب رول البوت.")
        return

    await ctx.send(f"تم فك السجن عن {member.mention} وإزالة رول السجن وإرجاع رولاته ({len(valid_restored_roles)} رول).")


@bot.command(name="ميوت")
@commands.guild_only()
@is_high_staff_check()
async def voice_mute_command(ctx: commands.Context, member: discord.Member, *, reason: str = "كتم صوتي إداري") -> None:
    if member.voice is None or member.voice.channel is None:
        await ctx.send(f"{member.mention} غير متصل بقناة صوتية حالياً.")
        return
    try:
        await member.edit(mute=True, reason=reason)
        await ctx.send(f"تم عمل ميوت صوتي لـ {member.mention} في الفويس. السبب: {reason}")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Mute Members لكتم العضو في الفويس.")


def main() -> None:
    raw_token = os.getenv(TOKEN_ENV_VAR)
    token = raw_token.strip().strip('"').strip("'") if raw_token else ""
    if not token:
        raise RuntimeError("Railway environment variable 'TOKEN' is missing or empty.")
    bot.run(token)


if __name__ == "__main__":
    main()
def compute_smart_member_stats(guild_id: int, member_id: int) -> Tuple[int, int, int, int, int, int, int, int, int, int, int]:
    msgs = chat_msg_counts.get((guild_id, member_id), 0)
    v_secs = voice_seconds_total.get((guild_id, member_id), 0)
    d_secs = voice_deafen_seconds.get((guild_id, member_id), 0)
    ud_secs = voice_undeafen_seconds.get((guild_id, member_id), 0)

    active_key = (guild_id, member_id)
    if active_key in voice_join_times:
        joined_at, was_deaf = voice_join_times[active_key]
        elapsed = max(0, int((discord.utils.utcnow() - joined_at).total_seconds()))
        v_secs += elapsed
        if was_deaf:
            d_secs += elapsed
        else:
            ud_secs += elapsed

    invites_cnt = invite_use_counts.get((guild_id, member_id), 0)
    inpublic_mins = v_secs // 60
    deafen_mins = d_secs // 60
    undeafen_mins = ud_secs // 60

    voice_ex = max(0, v_secs // 60)
    voice_lvl = max(1, (voice_ex // 300) + 1)
    voice_pct = max(8, min(100, int(((voice_ex % 300) / 300) * 100)))

    chat_ex = msgs * 25
    chat_lvl = max(1, (chat_ex // 250) + 1)
    chat_pct = max(8, min(100, int(((chat_ex % 250) / 250) * 100)))

    return (
        invites_cnt,
        inpublic_mins,
        deafen_mins,
        undeafen_mins,
        voice_lvl,
        voice_ex,
        voice_pct,
        chat_lvl,
        chat_ex,
        chat_pct,
        msgs,
    )


def get_current_thursday_info() -> Tuple[bool, str]:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        now_local = now_utc.astimezone(ZoneInfo("Africa/Khartoum"))
    except Exception:
        now_local = now_utc + datetime.timedelta(hours=2)
    return now_local.weekday() == 3, now_local.strftime("%Y-%m-%d")


@tasks.loop(minutes=30)
async def disappearance_radar_task() -> None:
    is_thursday, date_key = get_current_thursday_info()
    if not is_thursday:
        return

    now = discord.utils.utcnow()
    for guild in bot.guilds:
        target_channel: Optional[discord.TextChannel] = guild.system_channel
        if target_channel is None:
            for ch in guild.text_channels:
                if ch.permissions_for(guild.me).send_messages:
                    target_channel = ch
                    break
        if target_channel is None:
            continue

        candidates: List[Tuple[int, discord.Member, str]] = []
        for (gid, uid), msg_count in chat_msg_counts.items():
            if gid != guild.id or msg_count < 4:
                continue
            if (gid, uid) in radar_alerted_members:
                continue
            last_seen = last_seen_times.get((gid, uid))
            last_msg_info = last_message_records.get((gid, uid))
            if last_seen is None or last_msg_info is None:
                continue
            if (now - last_seen).total_seconds() / 3600.0 >= 24.0:
                member = guild.get_member(uid)
                if member is not None and not member.bot:
                    candidates.append((msg_count, member, last_msg_info[0]))

        if not candidates:
            continue

        candidates.sort(key=lambda item: item[0], reverse=True)
        _, missing_member, last_text = candidates[0]
        radar_alerted_members.add((guild.id, missing_member.id))

        snippet = last_text.strip().replace("\n", " ")
        if len(snippet) > 140:
            snippet = snippet[:137] + "..."

        await target_channel.send(
            f"رادار الخميس شغال يا {missing_member.mention}\n"
            f'اخر رسالة كتبتها في الشات كانت: "{snippet}"\n'
            f"وينك اختفيت يا زول؟ الشات مشتاق لتفاعلك وحضورك ({date_key})."
        )


@disappearance_radar_task.before_loop
async def before_radar_task() -> None:
    await bot.wait_until_ready()


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    if not disappearance_radar_task.is_running():
        disappearance_radar_task.start()


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    if message.guild is not None:
        gid = message.guild.id
        uid = message.author.id
        now = discord.utils.utcnow()

        chat_msg_counts[(gid, uid)] += 1
        last_seen_times[(gid, uid)] = now
        radar_alerted_members.discard((gid, uid))

        if message.content.strip():
            last_message_records[(gid, uid)] = (message.content.strip(), now, message.channel.id)
            if isinstance(message.channel, discord.TextChannel):
                recent_channel_activity[message.channel.id].append(
                    (uid, message.content.strip(), now, message.jump_url)
                )

    await bot.process_commands(message)


@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
    if member.bot:
        return

    key = (member.guild.id, member.id)
    now = discord.utils.utcnow()
    is_now_deaf = bool(after.self_deaf or after.deaf)

    if key in voice_join_times:
        joined_at, was_deaf = voice_join_times[key]
        elapsed = max(0, int((now - joined_at).total_seconds()))
        voice_seconds_total[key] += elapsed
        if was_deaf:
            voice_deafen_seconds[key] += elapsed
        else:
            voice_undeafen_seconds[key] += elapsed

    if after.channel is not None:
        voice_join_times[key] = (now, is_now_deaf)
        last_seen_times[key] = now
        radar_alerted_members.discard(key)
    else:
        voice_join_times.pop(key, None)
        last_seen_times[key] = now


@bot.command(name="فحص")
@commands.guild_only()
@is_high_staff_check()
async def check_command(ctx: commands.Context) -> None:
    guild = ctx.guild
    latency_ms = round(bot.latency * 1000)
    total_members = guild.member_count or len(guild.members)
    human_count = sum(1 for m in guild.members if not m.bot) if guild.members else None
    bot_count = sum(1 for m in guild.members if m.bot) if guild.members else None

    embed = discord.Embed(
        title="فحص حالة البوت والسيرفر",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="حالة البوت", value="متصل ويعمل", inline=True)
    embed.add_field(name="سرعة الاستجابة (Ping)", value=f"{latency_ms} ms", inline=True)
    embed.add_field(name="البادئة", value="-", inline=True)
    embed.add_field(name="اسم السيرفر", value=guild.name, inline=True)
    embed.add_field(name="إجمالي الأعضاء", value=str(total_members), inline=True)
    if human_count is not None and bot_count is not None:
        embed.add_field(name="البشر / البوتات", value=f"{human_count} بشر | {bot_count} بوت", inline=True)
    await ctx.send(embed=embed)


@bot.command(name="اعلان")
@commands.guild_only()
@is_high_staff_check()
async def announce_command(ctx: commands.Context, *, message: str) -> None:
    cleaned_message = message.strip()
    if not cleaned_message:
        await ctx.send("نص الإعلان فارغ.")
        return

    view = BroadcastConfirmationView(author_id=ctx.author.id, announcement_text=cleaned_message, timeout=120.0)
    preview_banner = await build_banner_attachment(ctx.guild)
    view.message = await ctx.send(
        content=f"معاينة الإعلان بواسطة {ctx.author.mention} (لديك 120 ثانية للتأكيد أو الإلغاء):\n\n{cleaned_message}",
        file=preview_banner,
        view=view,
    )


@bot.command(name="محكمة")
@commands.guild_only()
@is_high_staff_check()
async def court_command(
    ctx: commands.Context,
    defendant: Optional[discord.Member] = None,
    accuser: Optional[discord.Member] = None,
    *,
    reason: str = "مخالفة آداب الحديث في الشات",
) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("يجب فتح جلسة المحكمة داخل قناة نصية.")
        return
    if defendant is None or defendant.bot:
        await ctx.send("يرجى تحديد المتهم بمنشن صحيح.")
        return

    actual_accuser = accuser if (accuser is not None and not accuser.bot) else ctx.author
    excluded_ids = {defendant.id, actual_accuser.id, bot.user.id if bot.user else 0}
    panel = get_active_chat_candidates(ctx.channel, exclude_ids=excluded_ids, needed=3)
    if len(panel) < 3:
        await ctx.send("لا يوجد عدد كافٍ من الأعضاء المتفاعلين في الشات.")
        return

    global court_case_counter
    court_case_counter += 1
    case_id = court_case_counter

    judge_member, second_judge_member, lawyer_member = panel[0], panel[1], panel[2]
    court_embed = discord.Embed(
        title=f"جلسة محكمة وعدالة — قضية رقم #{case_id:04d}",
        description="تم فتح جلسة المحاكمة رسمياً وتعيين الأدوار من متفاعلي الشات.",
        color=discord.Color.dark_red(),
        timestamp=discord.utils.utcnow(),
    )
    court_embed.add_field(name="المتهم", value=defendant.mention, inline=True)
    court_embed.add_field(name="المدعي", value=actual_accuser.mention, inline=True)
    court_embed.add_field(name="الحاكم", value=judge_member.mention, inline=True)
    court_embed.add_field(name="القاضي", value=second_judge_member.mention, inline=True)
    court_embed.add_field(name="المحامي المدافع عن المتهم", value=lawyer_member.mention, inline=True)
    court_embed.add_field(name="سبب الجلسة", value=reason.strip() or "مخالفة في الشات", inline=False)

    view = TrialVoteView(
        case_id=case_id,
        guild_id=ctx.guild.id,
        channel_id=ctx.channel.id,
        admin_id=ctx.author.id,
        defendant=defendant,
        accuser=actual_accuser,
        judge=judge_member,
        lawyer=lawyer_member,
        charge_reason=reason.strip() or "مخالفة في الشات",
        case_archive=court_records,
    )
    view.message = await ctx.send(
        content=f"الحاكم: {judge_member.mention} | القاضي: {second_judge_member.mention} | المحامي: {lawyer_member.mention} | المتهم: {defendant.mention}",
        embed=court_embed,
        view=view,
    )


@bot.command(name="info")
@commands.guild_only()
@is_high_staff_check()
async def member_info_command(ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
    target = member if isinstance(member, discord.Member) else ctx.author
    stats = compute_smart_member_stats(ctx.guild.id, target.id)
    card_file = await generate_reference_style_card(
        member=target,
        invites_count=stats[0],
        inpublic_mins=stats[1],
        deafen_mins=stats[2],
        undeafen_mins=stats[3],
        voice_lvl=stats[4],
        voice_ex=stats[5],
        voice_pct=stats[6],
        chat_lvl=stats[7],
        chat_ex=stats[8],
        chat_pct=stats[9],
    )
    await ctx.send(content=f"{target.mention}", file=card_file)


@bot.command(name="مسح")
@commands.guild_only()
@is_high_staff_check()
async def clear_command(ctx: commands.Context, amount: int) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("هذا الأمر يعمل في القنوات النصية فقط.")
        return
    if amount < 1 or amount > 100:
        await ctx.send("حدد عدداً صحيحاً من 1 إلى 100.")
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    deleted = await ctx.channel.purge(limit=amount)
    notice = await ctx.send(f"تم حذف {len(deleted)} رسالة وتنظيف الشات.")
    await asyncio.sleep(4)
    try:
        await notice.delete()
    except discord.HTTPException:
        pass


async def get_jail_role_fast(guild: discord.Guild, jail_channel: discord.TextChannel) -> Optional[discord.Role]:
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)
    if jail_role is None:
        try:
            jail_role = await guild.create_role(name=JAIL_ROLE_NAME, reason="رول السجن لظهور قناة jail-chat فقط")
        except discord.Forbidden:
            return None

    if guild.id not in jail_prepared_guilds:
        jail_prepared_guilds.add(guild.id)

        async def _apply_overwrites(ch: discord.abc.GuildChannel) -> None:
            try:
                if ch.id == jail_channel.id:
                    await ch.set_permissions(jail_role, view_channel=True, send_messages=True, read_message_history=True, connect=False)
                else:
                    await ch.set_permissions(jail_role, view_channel=False, connect=False)
            except discord.Forbidden:
                pass

        await asyncio.gather(*(_apply_overwrites(ch) for ch in guild.channels))

    return jail_role


@bot.command(name="سجن")
@commands.guild_only()
@is_high_staff_check()
async def jail_command(ctx: commands.Context, member: discord.Member, *, reason: str = "مخالفة قوانين السيرفر") -> None:
    guild = ctx.guild
    jail_channel = discord.utils.get(guild.text_channels, name=JAIL_CHANNEL_NAME)
    if jail_channel is None:
        await ctx.send(f"لم يتم العثور على قناة باسم {JAIL_CHANNEL_NAME} في السيرفر.")
        return

    jail_role = await get_jail_role_fast(guild, jail_channel)
    if jail_role is None:
        await ctx.send("ليس لدى البوت صلاحية Manage Roles لإنشاء أو إدارة رول السجن.")
        return

    removable_roles = [
        r for r in member.roles
        if not r.is_default() and r.id != jail_role.id and r < guild.me.top_role
    ]
    key = (guild.id, member.id)
    if key not in jailed_saved_roles and removable_roles:
        jailed_saved_roles[key] = [r.id for r in removable_roles]

    try:
        tasks_to_run = []
        if removable_roles:
            tasks_to_run.append(member.remove_roles(*removable_roles, reason=f"سجن بواسطة {ctx.author}: {reason}"))
        if jail_role not in member.roles:
            tasks_to_run.append(member.add_roles(jail_role, reason=f"سجن بواسطة {ctx.author}: {reason}"))
        if tasks_to_run:
            await asyncio.gather(*tasks_to_run)
    except discord.Forbidden:
        await ctx.send("تعذر سحب أو إضافة الرولات. تأكد أن رول البوت أعلى من رولات العضو ولديه Manage Roles.")
        return

    await ctx.send(f"تم سجن {member.mention} وسحب رولاته ({len(removable_roles)} رول) ليظهر له شات {jail_channel.mention} فقط.")
    try:
        await jail_channel.send(content=f"{member.mention} تم سجنك بواسطة {ctx.author.mention}.\nالسبب: {reason}")
    except discord.Forbidden:
        pass


@bot.command(name="فك السجن")
@commands.guild_only()
@is_high_staff_check()
async def unjail_command(ctx: commands.Context, member: discord.Member) -> None:
    guild = ctx.guild
    key = (guild.id, member.id)
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)

    saved_ids = jailed_saved_roles.pop(key, [])
    valid_restored_roles = [
        role for rid in saved_ids
        if (role := guild.get_role(rid)) is not None and role < guild.me.top_role
    ]

    try:
        tasks_to_run = []
        if jail_role is not None and jail_role in member.roles:
            tasks_to_run.append(member.remove_roles(jail_role, reason=f"فك السجن بواسطة {ctx.author}"))
        if valid_restored_roles:
            tasks_to_run.append(member.add_roles(*valid_restored_roles, reason=f"إرجاع الرولات بعد فك السجن بواسطة {ctx.author}"))
        if tasks_to_run:
            await asyncio.gather(*tasks_to_run)
    except discord.Forbidden:
        await ctx.send("تعذر إرجاع الرولات أو إزالة رول السجن. تأكد من صلاحية Manage Roles وترتيب رول البوت.")
        return

    await ctx.send(f"تم فك السجن عن {member.mention} وإزالة رول السجن وإرجاع رولاته ({len(valid_restored_roles)} رول).")


@bot.command(name="ميوت")
@commands.guild_only()
@is_high_staff_check()
async def voice_mute_command(ctx: commands.Context, member: discord.Member, *, reason: str = "كتم صوتي إداري") -> None:
    if member.voice is None or member.voice.channel is None:
        await ctx.send(f"{member.mention} غير متصل بقناة صوتية حالياً.")
        return
    try:
        await member.edit(mute=True, reason=reason)
        await ctx.send(f"تم عمل ميوت صوتي لـ {member.mention} في الفويس. السبب: {reason}")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Mute Members لكتم العضو في الفويس.")


def main() -> None:
    raw_token = os.getenv(TOKEN_ENV_VAR)
    token = raw_token.strip().strip('"').strip("'") if raw_token else ""
    if not token:
        raise RuntimeError("Railway environment variable 'TOKEN' is missing or empty.")
    bot.run(token)


if __name__ == "__main__":
    main()
