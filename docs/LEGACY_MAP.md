# نقشه‌ی انتقال: نسخه‌ی قدیمی ← ماژول جدید

این فایل به‌صورت خودکار از جدول انتقال تولید شده است. برای هر تعریف سطح بالای فایل `kodbot_poro_max.py` قدیمی،
محدوده‌ی خطوط آن در نسخه‌ی قدیمی و ماژول مقصد در نسخه‌ی جدید آمده است. بدنه‌ی همه‌ی این تعریف‌ها
از نظر AST با نسخه‌ی قدیمی یکسان است (به‌جز دسترسی به ۵ تنظیم قابل‌تغییر از طریق `settings.<NAME>`).

دستورهای سطح بالای بی‌نام با `@<شماره‌ی خط>` نشان داده شده‌اند.

| ماژول جدید | تعریف‌ها (خطوط نسخه‌ی قدیمی) |
|---|---|
| `kodbot/core/logger.py` | `@223` (223–227)، `log` (228) |
| `kodbot/config/settings.py` | `TOKEN` (130)، `BASE_URL` (131)، `ADMIN_IDS` (133)، `PAYMENT_TOKEN` (134)، `CHANNEL_USERNAME` (135)، `INVITE_BASE` (136)، `REQUIRED_INVITES` (137)، `_env_int` (271–277)، `MAX_ZIP_MB` (297)، `MAX_ZIP_FILES` (298)، `MAX_UNZIPPED_MB` (299)، `MAX_ZIP_RATIO` (300)، `BALE_UPLOAD_LIMIT_MB` (301)، `MAX_DB_UPLOAD_MB` (302)، `MEDIA_SERVER_PORT` (353)، `PUBLIC_BASE_URL` (354) |
| `kodbot/config/constants.py` | `MAX_RESTART_ATTEMPTS` (149)، `RESTART_COOLDOWN` (150)، `DEFAULT_HELP_GUIDE` (152–158)، `IRAN_MIRRORS` (163–184)، `STDLIB_MODULES` (189–218)، `MB` (280)، `STAGING_MAX_AGE_HOURS` (303)، `BOT_BACKUPS_KEEP` (304)، `DB_EXTENSIONS` (307)، `DB_SIDE_SUFFIXES` (308)، `DB_SCAN_MAX_DEPTH` (309)، `ZIP_JUNK_DIRS` (312)، `ZIP_JUNK_FILES` (313)، `ZIP_JUNK_SUFFIXES` (314)، `ENTRY_PRIORITY` (317)، `ENV_KEY_RE` (320)، `MAX_ENV_VARS_PER_BOT` (321)، `MAX_ENV_VALUE_BYTES` (322)، `MAX_ENV_FILE_BYTES` (323)، `FORBIDDEN_ENV_KEYS` (324)، `FORBIDDEN_ENV_PREFIXES` (325)، `KODBOT_SECRET_KEYS` (327)، `KODBOT_SECRET_PREFIXES` (328)، `KODBOT_SECRET_WORDS` (329)، `INFRA_ENV_KEYS` (331–332)، `INFRA_ENV_PREFIXES` (333)، `MANAGEABLE_STATUSES` (336) |
| `kodbot/config/paths.py` | `_data_dir_env` (233)، `DATA_DIR` (234)، `@235` (235)، `@236` (236–245)، `DB_PATH` (247)، `DB_IS_FRESH` (251)، `@252` (252–258)، `BOTS_DIR` (260)، `LOGS_DIR` (261)، `LIBS_DIR` (262)، `@264` (264)، `@265` (265)، `@266` (266)، `STAGING_DIR` (283)، `PENDING_UPDATES_DIR` (285)، `BACKUPS_DIR` (287)، `TMP_EXPORT_DIR` (289)، `@290` (290–294)، `MEDIA_DIR` (347)، `@348` (348–351) |
| `kodbot/config/plans.py` | `PLANS` (551–666)، `SHOP_ITEMS` (668–694) |
| `kodbot/core/runtime.py` | `bot_processes` (145)، `bot_log_msgs` (146)، `bot_restart_count` (147)، `bot_last_restart` (148) |
| `kodbot/core/background.py` | `_run_async` (11264–11271) |
| `kodbot/utils/jalali.py` | `PERSIAN_MONTHS` (45–48)، `PERSIAN_WEEKDAYS` (50)، `gregorian_to_jalali` (52–104)، `format_persian_datetime` (106–114)، `format_persian_date` (116–123) |
| `kodbot/utils/files.py` | `_is_within` (1765–1772)، `sha256_file` (1775–1780)، `sanitize_filename` (1783–1789)، `_md_code` (1792–1794)، `_dir_size` (1821–1834)، `fmt_size` (1837–1843) |
| `kodbot/db/connection.py` | `get_db` (701–706) |
| `kodbot/db/schema.py` | `init_db` (9043–9487) |
| `kodbot/db/users.py` | `get_user` (709–712)، `upsert_user` (715–727) |
| `kodbot/db/settings_store.py` | `get_setting` (730–736)، `set_setting` (739–748)، `_json_get_setting` (786–793)، `_json_set_setting` (795–796) |
| `kodbot/db/user_state.py` | `set_state` (1062–1069)، `get_state` (1072–1077)، `clear_state` (1080–1083) |
| `kodbot/bale/client.py` | `api` (798–808)، `send_message` (811–823)، `edit_message` (826–835)، `answer_callback` (838–843)، `send_document` (846–851)، `send_photo` (854–856)، `get_updates` (878–884)، `delete_message` (887–888) |
| `kodbot/bale/keyboards.py` | `inline_keyboard` (1027–1041)، `glass_keyboard` (1044–1055) |
| `kodbot/bale/messaging.py` | `_send_plain` (11274–11279)، `_send_md_safe` (11282–11287)، `_edit_md_safe` (11290–11296)، `_send_document_big` (11299–11308) |
| `kodbot/media/server.py` | `register_media_file` (357–384)، `secrets_token` (387–390)، `build_media_public_url` (393–404)، `_MediaRequestHandler` (407–525)، `_run_media_server` (528–537)، `start_media_server` (540–545) |
| `kodbot/access/admins.py` | `get_admin_ids` (1091–1099)، `sync_admin_globals` (1101–1104)، `is_admin` (1124–1125) |
| `kodbot/access/membership.py` | `get_required_channels` (1127–1139)، `set_required_channels` (1141–1147)، `verify_required_channels` (1149–1169)، `check_activation` (1193–1208)، `is_active_user` (1210–1218) |
| `kodbot/access/plans.py` | `check_plan_limit` (1220–1253)، `get_effective_plan` (1256–1260) |
| `kodbot/ui/menus.py` | `main_menu` (9489–9498)، `MAIN_MENU_TEXT` (9500–9503)، `build_join_keyboard` (1171–1176)، `send_membership_prompt` (1178–1191) |
| `kodbot/services/points.py` | `add_points` (1267–1274)، `get_points` (1277–1279)، `spend_points` (1282–1289) |
| `kodbot/services/invites.py` | `get_invite_link` (1296–1297)، `_invite_lock` (1300)، `process_invite` (1303–1327)، `activate_user` (1330–1337) |
| `kodbot/services/notifications.py` | `_notify_admins` (9034–9041) |
| `kodbot/services/broadcast.py` | `send_broadcast` (891–922)، `_broadcast_to_all_users` (929–1007)، `_send_media_broadcast` (1009–1025) |
| `kodbot/services/pricing.py` | `load_saved_prices_into_plans` (751–779) |
| `kodbot/services/discounts.py` | `validate_discount_code` (4742–4775)، `apply_discount_code` (4778–4785)، `create_discount_code` (5666–5682) |
| `kodbot/services/payments.py` | `send_invoice` (859–875)، `_activate_subscription` (4578–4637) |
| `kodbot/services/request_locks.py` | `_admin_reply_and_lock` (4193–4197)، `_mark_locked` (4199–4215)، `_ensure_request_lock_table` (4217–4229) |
| `kodbot/services/libraries.py` | `_do_lib_install` (4349–4395)، `process_custom_lib_code` (7099–7104) |
| `kodbot/services/reports.py` | `handle_weekly_stats_send` (4851–4922)، `announce_weekly_winners` (4942–4971)، `generate_colored_terminal_pdf` (7222–7339) |
| `kodbot/services/lottery.py` | `draw_lottery` (6259–6303) |
| `kodbot/services/content.py` | `_render_news_text` (8900–8904)، `_render_about_text` (8906–8908) |
| `kodbot/services/web_scrape.py` | `_get_domain` (8258–8273)، `_today_scrape_count` (8276–8283)، `_get_scrape_limit` (8286–8299)، `_extract_site_zip` (8302–8368)، `SCRAPE_LIMITS` (8570–8575) |
| `kodbot/services/emoji.py` | `_emoji_codepoint` (8578–8584)، `_find_kitchen_url` (8587–8610)، `_is_emoji` (8613–8623)، `_extract_emojis` (8626–8646)، `_emoji_to_gif_url` (8823–8826) |
| `kodbot/services/web_templates.py` | `WEB_TEMPLATES_DATA` (11081–11129) |
| `kodbot/services/hosting/errors.py` | `DeployError` (1700–1701)، `BotBusyError` (1704–1705)، `BUSY_MESSAGE` (1708)، `_TooBigError` (2389–2390)، `_UpdateFailed` (3041–3042) |
| `kodbot/services/hosting/locks.py` | `bot_op_locks` (1711)، `_bot_op_locks_guard` (1712)، `bots_in_maintenance` (1713)، `_maintenance_guard` (1714)، `_get_bot_op_lock` (1717–1723)، `bot_op_lock` (1727–1736)، `maintenance` (1740–1748)، `is_bot_in_maintenance` (1751–1753)، `bot_operation` (1757–1761) |
| `kodbot/services/hosting/project.py` | `list_project_files` (1846–1861)، `get_bot_row` (1864–1866)، `bot_project_dir` (1869–1874)، `build_manifest` (1878–1888)، `get_bot_manifest` (1891–1924)، `diff_manifests` (1927–1935)، `allocate_bot_dir` (2675–2684)، `bot_name_exists` (2687–2694)، `_prune_empty_dirs` (3026–3038) |
| `kodbot/services/hosting/db_files.py` | `is_db_file_name` (1797–1798)، `is_db_side_file_name` (1801–1803)، `is_db_related_name` (1806–1807)، `remove_db_side_files` (1810–1818)، `find_db_files` (1939–1954)، `_count_db_tables` (1957–1968)، `_sqlite_snapshot` (1992–2017)، `_snapshot_or_copy` (2020–2027)، `validate_sqlite_file` (2030–2057) |
| `kodbot/services/hosting/databases.py` | `list_bot_db_files` (1971–1989)، `_resolve_db_targets` (3286–3291)، `_reset_sqlite_file` (3294–3332)، `db_export_service` (3335–3382)، `_db_destructive` (3385–3431)، `db_reset_service` (3434–3439)، `db_delete_service` (3442–3448)، `db_apply_files_service` (3451–3527)، `extract_db_files_from_zip` (3530–3572) |
| `kodbot/services/hosting/backups.py` | `create_bot_backup` (2061–2119)، `prune_bot_backups` (2122–2131)، `restore_db_backup` (2134–2154)، `restore_code_backup` (2157–2187)، `_latest_code_backup` (2190–2198) |
| `kodbot/services/hosting/env_vars.py` | `is_forbidden_env_key` (2201–2203)، `normalize_env_key` (2206–2211)، `parse_env_text` (2214–2245)، `list_bot_env_vars` (2248–2254)، `mask_env_value` (2257–2262)، `set_bot_env_vars` (2265–2296)، `delete_bot_env_var` (2299–2303)، `clear_bot_env_vars` (2306–2310)، `_is_kodbot_secret_env` (2313–2319)، `build_bot_env` (2322–2337) |
| `kodbot/services/hosting/staging.py` | `cleanup_old_staging` (2340–2360)، `new_staging_dir` (2363–2370)، `staging_root` (2373–2380)، `remove_staging` (2383–2386)، `download_bale_file` (2393–2431)، `_safe_member_path` (2435–2443)، `extract_zip_safely` (2446–2534)، `finalize_staged_project` (2697–2719) |
| `kodbot/services/hosting/code_analysis.py` | `_load_user_lib_mappings` (2538–2550)، `_project_py_files` (2553–2554)، `validate_project_code` (2557–2612)، `find_entry_candidates` (2615–2627)، `summarize_project` (2630–2647)، `prepare_project_from_zip` (2650–2672) |
| `kodbot/services/hosting/requirements.py` | `_local_module_names` (2723–2736)، `_bot_py_files` (2739–2753)، `collect_bot_requirements` (2756–2782)، `_pip_install_cmd` (2785–2788)، `install_bot_requirements_sync` (2791–2841)، `extract_imports_from_file` (3864–3882)، `auto_install_bot_requirements` (3885–3949) |
| `kodbot/services/hosting/logs.py` | `generate_html_log` (1354–1413)، `_render_html_log_from_file` (1416–1435)، `_send_bot_log_html` (1437–1441)، `stream_logs` (1612–1688)، `read_bot_log_tail` (2885–2895) |
| `kodbot/services/hosting/process.py` | `_terminate_bot_process` (1444–1491)، `start_bot_process` (1494–1610)، `get_bot_resources` (3674–3702) |
| `kodbot/services/hosting/control.py` | `_set_bot_fields` (2844–2850)، `_reset_restart_counters` (2853–2855)، `_stop_for_maintenance` (2858–2862)، `_resume_bot` (2865–2870)، `_wait_process_alive` (2873–2882)، `_guard_bot` (2898–2906) |
| `kodbot/services/hosting/lifecycle.py` | `stop_bot_service` (2909–2924)، `restart_bot_service` (2927–2954)، `_restore_missing_manifest_files` (2957–2976)، `redeploy_bot_service` (2979–3023)، `delete_bot_service` (3230–3282) |
| `kodbot/services/hosting/updates.py` | `apply_bot_update` (3045–3059)، `_apply_bot_update_locked` (3062–3204)، `cancel_pending_updates_for_bot` (3207–3227) |
| `kodbot/tasks/watchdog.py` | `watchdog_monitor` (3579–3658)، `start_watchdog` (3663–3667) |
| `kodbot/tasks/weekly.py` | `weekly_scheduler` (4930–4939) |
| `kodbot/handlers/start.py` | `handle_start` (9505–9540) |
| `kodbot/handlers/hosting/common.py` | `BOT_STATUS_MAP` (11236–11242)، `MANAGED_FLOW_STATES` (11245–11250)، `_UPLOAD_FLOWS` (11252–11257)، `_status_dot` (11260–11261)، `_abort_managed_flow` (11311–11320)، `_load_bot_for_actor` (11323–11330)، `_back_cb` (11333–11334)، `_log_cb` (11337–11338)، `_notify_owner_of_admin_action` (11341–11346) |
| `kodbot/handlers/hosting/bots.py` | `handle_bots_menu` (3737–3767)، `handle_bot_monitor` (3704–3731)، `handle_bot_full_export` (3772–3825)، `handle_bot_info` (11352–11388)، `handle_stop_bot` (11391–11401)، `handle_restart_bot` (11404–11435)، `handle_bot_redeploy` (11438–11462)، `handle_bot_redeploy_ok` (11465–11474)، `_do_redeploy` (11477–11502)، `handle_admin_redeploy_bot` (11505–11508)، `handle_delete_bot_confirm` (11514–11533)، `handle_delete_bot_final` (11536–11558)، `handle_admin_delete_bot` (11561–11581)، `handle_admin_delete_bot_ok` (11584–11599)، `handle_admin_stop_bot` (11602–11610)، `handle_admin_restart_bot` (11613–11624) |
| `kodbot/handlers/hosting/upload.py` | `_project_summary_text` (11630–11650)، `_upload_buttons` (11653–11660)، `_show_entry_pick` (11663–11671)، `_handle_project_upload` (11674–11812)، `handle_deploy_entry_pick` (11815–11839)، `handle_flow_cancel` (11842–11856) |
| `kodbot/handlers/hosting/deploy.py` | `handle_deploy_new` (3828–3851)، `handle_deploy_states_message` (11859–11871)، `handle_deploy_name` (11877–11905)، `handle_deploy_file` (11908–11909)، `_structure_block` (11912–11917)، `handle_deploy_submit` (11920–12028)، `handle_admin_approve_deploy` (3956–4022)، `handle_admin_reject_deploy` (4025–4047) |
| `kodbot/handlers/hosting/update.py` | `_pending_update_for_bot` (12033–12044)، `handle_bot_update` (12047–12074)، `handle_bot_update_file` (12077–12078)، `handle_bot_update_submit` (12081–12201)، `_do_admin_direct_update` (12204–12254)، `handle_admin_approve_update` (12257–12274)، `_do_apply_update_request` (12277–12351)، `handle_admin_reject_update` (12354–12369)، `finish_reject_update` (12372–12391) |
| `kodbot/handlers/hosting/database.py` | `_db_page_cb` (12397–12398)، `handle_bot_db` (12401–12429)، `_db_pick_or_continue` (12432–12449)، `_db_dispatch_op` (12452–12482)، `_db_simple_entry` (12485–12492)، `handle_bot_db_dl` (12495–12508)، `handle_bot_db_reset` (12511–12512)، `handle_bot_db_del` (12515–12516)، `handle_bot_db_rep` (12519–12520)، `handle_bot_db_up` (12523–12534)، `handle_bot_db_pick` (12537–12556)، `_do_db_download` (12559–12586)، `_db_result_text` (12589–12599)، `_confirmed_db_state` (12602–12614)، `handle_bot_db_reset_ok` (12617–12623)، `handle_bot_db_del_ok` (12626–12632)، `_do_db_destructive` (12635–12646)، `handle_bot_db_file` (12649–12740)، `handle_bot_db_rep_ok` (12743–12762)، `_do_db_apply` (12765–12787)، `handle_admin_bot_db` (13005–13009) |
| `kodbot/handlers/hosting/env.py` | `_env_restart_buttons` (12793–12797)، `handle_bot_env` (12800–12824)، `handle_bot_env_add` (12827–12838)، `handle_bot_env_import` (12841–12851)، `_apply_env_pairs` (12854–12870)، `handle_bot_env_text` (12873–12896)، `handle_bot_env_file` (12899–12930)، `handle_bot_env_show` (12933–12948)، `handle_bot_env_del` (12951–12961)، `handle_bot_env_del_ok` (12964–12975)، `handle_bot_env_clear` (12978–12988)، `handle_bot_env_clear_ok` (12991–13002) |
| `kodbot/handlers/libraries.py` | `handle_install_lib` (4231–4259)، `handle_install_lib_name` (4262–4346)، `handle_admin_approve_lib` (4050–4080)، `handle_admin_reject_lib` (4087–4110)، `handle_custom_lib` (7052–7083)، `handle_new_custom_lib` (7086–7096) |
| `kodbot/handlers/commerce/shop.py` | `handle_shop_menu` (4398–4416)، `handle_buy_item` (4419–4475) |
| `kodbot/handlers/commerce/subscription.py` | `handle_sub_menu` (4482–4501)، `handle_view_plan` (4504–4536)، `handle_checkout` (4539–4575)، `handle_pay_now` (4640–4701)، `handle_pre_checkout` (4704–4709)، `handle_successful_payment` (4712–4735)، `handle_upgrade_plan_menu` (8958–8968) |
| `kodbot/handlers/community/profile.py` | `handle_points_menu` (7111–7137)، `handle_my_profile` (7144–7177)، `handle_top_users` (7184–7215)، `handle_about_me_menu` (8983–9017) |
| `kodbot/handlers/community/challenges.py` | `handle_challenges` (6829–6849)، `handle_challenge_lottery_menu` (6852–6860)، `handle_lottery_menu` (6863–6883)، `_lottery_join_lock` (6886)، `handle_join_lottery` (6889–6932)، `handle_lottery_menu_new` (6935–6960)، `handle_join_lottery_points` (6968–7003)، `handle_spend_lottery` (7006–7045) |
| `kodbot/handlers/community/tickets.py` | `handle_ticket_menu` (6716–6743)، `handle_new_ticket` (6746–6756) |
| `kodbot/handlers/community/bot_store.py` | `_bot_store_rows` (6365–6370)، `handle_bot_store_menu` (6372–6382)، `handle_bot_store_candidate` (6384–6395)، `handle_bot_store_pick` (6397–6407)، `handle_bot_store_selected` (6409–6420)، `handle_bot_store_display_name` (6422–6434)، `handle_bot_store_promo_text` (6436–6448)، `handle_bot_store_description` (6450–6470)، `handle_bot_store_submit` (6473–6511)، `handle_bot_store_featured` (6573–6587) |
| `kodbot/handlers/community/enterprise.py` | `handle_enterprise_request` (4793–4801) |
| `kodbot/handlers/community/info.py` | `handle_news_main` (8910–8913)، `handle_about_main` (8915–8918)، `handle_help_guide` (8920–8925)، `handle_assistant_code_menu` (8932–8950)، `handle_contact_team_menu` (8971–8980) |
| `kodbot/handlers/admin/panel.py` | `handle_admin_panel` (9020–9032)، `handle_admin_stats_menu` (6589–6600)، `handle_admin_payment_menu` (6686–6697)، `handle_admin_manage_menu` (6700–6713)، `handle_admin_communication_menu` (6047–6057)، `handle_admin_challenge_lottery_menu` (6180–6190) |
| `kodbot/handlers/admin/requests.py` | `handle_pending_requests` (6098–6127)، `handle_view_request` (6130–6173)، `handle_admin_approve_enterprise` (4120–4156)، `handle_admin_reject_enterprise` (4159–4186) |
| `kodbot/handlers/admin/users.py` | `handle_user_management` (4978–4987)، `handle_search_user_prompt` (4989–5003)، `handle_view_users_list` (5006–5057)، `handle_admin_search_user` (5060–5112)، `handle_admin_user_detail` (5115–5149)، `handle_admin_block_user` (5151–5168)، `handle_block_confirm` (5171–5200)، `handle_admin_change_plan` (5203–5221)، `handle_set_user_plan` (5224–5247) |
| `kodbot/handlers/admin/bots.py` | `handle_admin_bots_menu` (5254–5263)، `handle_admin_bots_list` (5265–5288)، `handle_admin_search_bot_prompt` (5290–5297)، `handle_admin_bot_detail` (5299–5336)، `handle_admin_bot_owner` (5338–5341)، `handle_admin_promote_bot_prompt` (5343–5350)، `handle_admin_promote_bot` (5352–5376)، `handle_admin_view_bot_log` (5378–5387) |
| `kodbot/handlers/admin/libraries.py` | `handle_admin_libraries_menu` (5395–5410)، `handle_admin_library_detail` (5412–5433)، `handle_admin_library_delete` (5435–5453)، `handle_admin_delete_library` (5455–5466)، `handle_admin_library_owner` (5469–5474) |
| `kodbot/handlers/admin/finance.py` | `handle_subscription_mgmt` (5481–5501)، `handle_plan_subscribers` (5504–5552)، `handle_revenue_panel` (5559–5596)، `handle_payment_token_panel` (5603–5621)، `handle_change_payment_token` (5624–5637)، `handle_discount_panel` (5645–5663) |
| `kodbot/handlers/admin/settings.py` | `handle_admin_settings` (5689–5706)، `handle_change_channel` (5708–5717)، `handle_change_invite_base` (5720–5730)، `handle_change_required_invites` (5733–5743)، `handle_change_prices` (5746–5760)، `handle_change_plan_price` (5763–5783)، `handle_edit_price` (5786–5801) |
| `kodbot/handlers/admin/content.py` | `handle_admin_news_menu` (5808–5818)، `handle_admin_about_menu` (5820–5830)، `handle_admin_news_input` (5858–5902)، `handle_admin_edit_help_guide` (6027–6040) |
| `kodbot/handlers/admin/managers.py` | `handle_admin_make_manager` (1107–1122)، `handle_admin_channels_menu` (5832–5843)، `handle_admin_managers_menu` (5845–5856)، `handle_admin_add_manager_prompt` (5904–5911)، `handle_admin_remove_manager_prompt` (5913–5920)، `handle_admin_add_channel_prompt` (5922–5929)، `handle_admin_remove_channel_prompt` (5931–5938)، `handle_admin_add_manager` (5941–5960)، `handle_admin_remove_manager` (5963–5986)، `handle_admin_add_channel` (5989–6008)، `handle_admin_remove_channel` (6011–6025) |
| `kodbot/handlers/admin/communication.py` | `handle_broadcast_msg` (6060–6067)، `handle_broadcast_content` (6069–6096) |
| `kodbot/handlers/admin/engagement.py` | `handle_challenge_admin` (6193–6208)، `handle_list_challenges_admin` (6211–6234)، `handle_lottery_admin` (6241–6256) |
| `kodbot/handlers/admin/bot_store.py` | `_bot_store_pending_rows` (6310–6315)، `handle_admin_bot_store` (6317–6336)، `handle_admin_botstore_review` (6338–6363)، `handle_botstore_approve` (6513–6548)، `handle_botstore_reject` (6550–6571) |
| `kodbot/handlers/admin/stats.py` | `handle_realtime_stats` (4816–4848)، `handle_stats_dashboard` (6603–6683) |
| `kodbot/handlers/admin/tickets.py` | `handle_tickets_admin` (6759–6778)، `handle_admin_view_ticket` (6781–6822) |
| `kodbot/handlers/web/projects.py` | `handle_web_assistant_menu` (7346–7394)، `handle_web_manage_projects` (7397–7428)، `handle_web_new_project` (7431–7482)، `handle_web_new_project_with_template` (7485–7498)، `handle_web_edit_project` (7501–7533)، `handle_web_preview` (7695–7748)، `handle_web_download` (7751–7779)، `handle_web_download_zip` (7782–7806)، `handle_web_download_html` (7809–7832)، `handle_web_download_preview` (7835–7855)، `handle_web_delete_project` (7858–7889)، `handle_web_delete_confirm` (7892–7905)، `handle_web_templates` (7908–7920)، `handle_use_template` (7922–7934)، `handle_web_create_group` (8145–8153)، `handle_web_share_project` (8155–8177) |
| `kodbot/handlers/web/editor.py` | `handle_web_edit_html` (7536–7557)، `handle_web_edit_html_code` (7560–7586)، `handle_web_add_text` (7589–7597)، `handle_web_edit_css` (7600–7619)، `handle_web_edit_css_code` (7622–7645)، `handle_web_edit_js` (7648–7666)، `handle_web_edit_js_code` (7669–7692) |
| `kodbot/handlers/web/helpers.py` | `handle_web_add_element` (7940–7993)، `handle_web_css_helper` (7996–8047)، `handle_web_js_snippet` (8050–8096)، `handle_web_tutorial` (8103–8123)، `handle_web_examples` (8126–8142) |
| `kodbot/handlers/web/tools.py` | `handle_web_site_assistant` (8183–8196)، `handle_web_tools_menu` (8199–8216)، `handle_web_scrape_menu` (8219–8250)، `handle_web_scrape_request_prompt` (8253–8255)، `handle_web_scrape_url_input` (8371–8489)، `handle_scrape_approve` (8492–8536)، `handle_scrape_reject` (8539–8560) |
| `kodbot/handlers/fun.py` | `handle_emoji_mixer_menu` (8649–8670)، `handle_emoji_mixer_help` (8673–8693)، `handle_emoji_mix_input` (8696–8781)، `handle_unicode_fun_menu` (8788–8802)، `handle_emoji_to_gif_menu` (8805–8820)، `handle_emoji_to_gif_input` (8829–8890) |
| `kodbot/handlers/router.py` | `handle_callback_query` (9557–10225)، `handle_message` (10232–11074) |
| `kodbot/app.py` | `process_update` (9542–9554)، `main` (11131–11205) |

## موارد ویژه

| تعریف قدیمی | مقصد |
|---|---|
| `handle_callback_query` (9557–10225) | kodbot/handlers/router.py + kodbot/handlers/routes/*.py (شاخه‌ها بین ۷ دامنه تقسیم شدند) |
| `handle_message` (10232–11074) | kodbot/handlers/router.py + kodbot/handlers/routes/*.py (stateها بین ۷ دامنه تقسیم شدند) |
| بنر `print(...)` (1–7) و `if __name__ == "__main__"` (13015–13016) | `kodbot_poro_max.py` (نقطه‌ی ورود) |
| `try: import resource` (37–40) | هر ماژولی که `resource` را لازم دارد (`kodbot/services/hosting/process.py`) |
| importهای سطح بالا (9–36) | در هر ماژول فقط importهای واقعاً استفاده‌شده تولید شد؛ دو import بلااستفاده (`importlib` و `html` — نام `html` فقط به‌عنوان متغیر محلی استفاده می‌شد) حذف شدند |
