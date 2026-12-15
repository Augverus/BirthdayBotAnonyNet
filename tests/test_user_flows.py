"""Tests for the private user-facing flows in ``main``."""
import json
from types import SimpleNamespace

import calendar_utils as cal
import config
import main
import store
import ui
from tests.support import AsyncBotTestCase, FakeBot, FakeCallback, FakeMessage, FakeState, private_chat, user


class UserFlowTestCase(AsyncBotTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.bot = FakeBot()
        self.state = FakeState()
        store.track_user(user(7, 'Test', 'User', 'tuser'), 'seed', 'message')

    def msg(self, text, uid=7, **kwargs):
        return FakeMessage(text=text, from_user=user(uid), chat=private_chat(uid), **kwargs)

    def cb(self, data, uid=7, message=None, cid='cb'):
        return FakeCallback(data, from_user=user(uid), message=message or self.msg(''), cid=cid)

    # --- greeting and static commands -------------------------------------
    async def test_start_greets_user(self):
        message = self.msg('/start')
        await main.start_handler(message, self.state, self.bot)
        self.assertIn('Test User', message.last_answer)
        self.assertNotIn('/admin', message.last_answer)

    async def test_start_mentions_admin_panel_for_admins(self):
        store.track_user(user(1001, 'Boss'), 'k', 'message')
        message = self.msg('/start', uid=1001)
        await main.start_handler(message, self.state, self.bot)
        self.assertIn('/admin', message.last_answer)

    async def test_start_shows_birthday_when_registered(self):
        store.update_user(7, month=3, day=12, notification=1)
        message = self.msg('/start')
        await main.start_handler(message, self.state, self.bot)
        self.assertIn('12 خرداد', message.last_answer)

    async def test_id_help_and_cancel(self):
        message = self.msg('/id')
        await main.id_handler(message)
        self.assertIn('7', message.last_answer)

        help_message = self.msg('/help')
        await main.help_handler(help_message)
        self.assertIn('/mybirthday', help_message.last_answer)
        self.assertNotIn('/admin', help_message.last_answer)

        store.track_user(user(1001, 'Boss'), 'k2', 'message')
        admin_help = self.msg('/help', uid=1001)
        await main.help_handler(admin_help)
        self.assertIn('/admin', admin_help.last_answer)

        self.state.data = {'a': 1}
        cancel = self.msg('/cancel')
        await main.cancel_handler(cancel, self.state)
        self.assertEqual(self.state.data, {})

    async def test_fallback_guides_to_help(self):
        message = self.msg('سلام')
        await main.fallback(message)
        self.assertIn('/help', message.last_answer)

    async def test_edited_message_handler_is_a_noop(self):
        self.assertIsNone(await main.edited_message(self.msg('x')))

    # --- own birthday registration ----------------------------------------
    async def test_register_starts_year_flow(self):
        message = self.msg(ui.BTN_REGISTER)
        await main.register_handler(message, self.state)
        self.assertEqual(self.state.state, main.MyBirthdayFlow.year)
        self.assertIn('سال تولد', message.last_answer)

    async def test_obsolete_birthday_keyboard_shows_alert(self):
        callback = self.cb('back_to_months')
        await main.obsolete_birthday_keyboard(callback)
        self.assertTrue(callback.answers[-1]['show_alert'])

    async def test_year_month_day_flow_saves_birthday(self):
        await main.register_handler(self.msg(ui.BTN_REGISTER), self.state)
        await main.my_birthday_year(self.msg('1370'), self.state, self.bot)
        self.assertEqual(self.state.state, main.MyBirthdayFlow.month)
        await main.my_birthday_month(self.msg('1'), self.state)
        self.assertEqual(self.state.state, main.MyBirthdayFlow.day)
        await main.my_birthday_day(self.msg('31'), self.state, self.bot)
        registered = store.user(7)
        self.assertEqual(
            (registered['birth_year'], registered['month'], registered['day'], registered['notification']),
            (1370, 1, 31, 1),
        )

    async def test_my_birthday_flow_rejects_invalid_month_and_day(self):
        await main.register_handler(self.msg(ui.BTN_REGISTER), self.state)
        await main.my_birthday_year(self.msg('1370'), self.state, self.bot)
        bad_month = self.msg('99')
        await main.my_birthday_month(bad_month, self.state)
        self.assertEqual(self.state.state, main.MyBirthdayFlow.month)
        await main.my_birthday_month(self.msg('7'), self.state)
        bad_day = self.msg('31')
        await main.my_birthday_day(bad_day, self.state, self.bot)
        self.assertEqual(self.state.state, main.MyBirthdayFlow.day)
        self.assertIsNone(store.user(7)['month'])

    async def test_setbirthday_command(self):
        await main.setbirthday_command(self.msg('/setbirthday 1370 5 10'), self.bot)
        registered = store.user(7)
        self.assertEqual((registered['birth_year'], registered['month'], registered['day']), (1370, 5, 10))

    async def test_setbirthday_rejects_bad_arguments(self):
        message = self.msg('/setbirthday 13 40')
        await main.setbirthday_command(message, self.bot)
        self.assertIn('فرمت', message.last_answer)
        self.assertIsNone(store.user(7)['month'])

    # --- notification and countdown ---------------------------------------
    async def test_notification_toggle(self):
        store.update_user(7, month=1, day=1, notification=1)
        await main.notification_handler(self.msg(ui.BTN_OFF))
        self.assertEqual(store.user(7)['notification'], 0)
        await main.notification_handler(self.msg(ui.BTN_ON))
        self.assertEqual(store.user(7)['notification'], 1)

    async def test_notification_requires_registered_birthday(self):
        message = self.msg(ui.BTN_ON)
        await main.notification_handler(message)
        self.assertIn('ثبت', message.last_answer)
        self.assertEqual(store.user(7)['notification'], 1)

    async def test_countdown_and_elapsed_buttons(self):
        store.update_user(7, month=1, day=1, notification=1)
        until = self.msg(ui.BTN_UNTIL)
        await main.birthday_handler(until)
        self.assertIn('روز', until.last_answer)
        since = self.msg(ui.BTN_SINCE)
        await main.birthday_handler(since)
        self.assertIn('گذشته', since.last_answer)

    async def test_countdown_requires_registration(self):
        message = self.msg(ui.BTN_UNTIL)
        await main.birthday_handler(message)
        self.assertIn('ثبت نکردی', message.last_answer)

    async def test_delete_birthday_flow(self):
        store.update_user(7, month=3, day=3, notification=1)
        prompt = self.msg('/deletebirthday')
        await main.deletebirthday_handler(prompt)
        self.assertTrue(prompt.answers[-1]['reply_markup'])
        await main.delete_callback(self.cb('user:delete'))
        deleted = store.user(7)
        self.assertIsNone(deleted['month'])
        self.assertEqual(deleted['notification'], 0)

    async def test_home_callback_clears_state(self):
        self.state.data = {'x': 1}
        callback = self.cb('user:home')
        await main.home_callback(callback, self.state)
        self.assertEqual(self.state.data, {})
        self.assertTrue(callback.message.answers)

    # --- friends birthdays -------------------------------------------------
    async def test_friends_listing_when_empty(self):
        message = self.msg(ui.BTN_FRIENDS)
        await main.friends_entry(message, self.state)
        self.assertIn('هنوز تولدی ثبت نکرده', message.last_answer)

    async def test_friend_add_flow_saves_friend(self):
        await main.friend_add_start(self.cb('friend:add'), self.state)
        self.assertEqual(self.state.state, main.FriendBirthdayFlow.name)

        await main.friend_name(self.msg('Sara'), self.state)
        self.assertEqual(self.state.state, main.FriendBirthdayFlow.year)

        await main.friend_year(self.msg('1375'), self.state)
        self.assertEqual(self.state.state, main.FriendBirthdayFlow.month)

        await main.friend_month(self.msg('2'), self.state)
        self.assertEqual(self.state.state, main.FriendBirthdayFlow.day)

        await main.friend_day(self.msg('15'), self.state)
        self.assertIsNone(self.state.state)

        await main.friend_save(self.cb('friend:notify:1'), self.state)
        rows = store.friend_birthdays(7)
        self.assertEqual(
            [(r['name'], r['year'], r['month'], r['day'], r['notification']) for r in rows],
            [('Sara', 1375, 2, 15, 1)],
        )

    async def test_friend_name_validation_and_cancel(self):
        await main.friend_add_start(self.cb('friend:add'), self.state)

        too_long = self.msg('x' * 81)
        await main.friend_name(too_long, self.state)
        self.assertIn('۸۰', too_long.last_answer)
        self.assertEqual(self.state.state, main.FriendBirthdayFlow.name)

        cancel = self.msg('/cancel')
        await main.friend_name(cancel, self.state)
        self.assertIsNone(self.state.state)

    async def test_friend_flow_rejects_bad_month_and_mismatched_day(self):
        await main.friend_add_start(self.cb('friend:add'), self.state)
        await main.friend_name(self.msg('Zed'), self.state)
        await main.friend_year(self.msg('1375'), self.state)

        bad_month = self.msg('13')
        await main.friend_month(bad_month, self.state)
        self.assertEqual(self.state.state, main.FriendBirthdayFlow.month)

        await main.friend_month(self.msg('7'), self.state)
        invalid_day = self.msg('31')
        await main.friend_day(invalid_day, self.state)
        self.assertEqual(self.state.state, main.FriendBirthdayFlow.day)
        self.assertEqual(store.friend_birthdays(7), [])

    async def test_friend_limit_message(self):
        for i in range(50):
            store.add_friend_birthday(7, f'friend {i}', 1, 1, True)
        await main.friend_add_start(self.cb('friend:add'), self.state)
        await main.friend_name(self.msg('Extra'), self.state)
        await main.friend_year(self.msg('1375'), self.state)
        await main.friend_month(self.msg('1'), self.state)
        await main.friend_day(self.msg('1'), self.state)
        callback = self.cb('friend:notify:0')
        await main.friend_save(callback, self.state)
        self.assertIn('۵۰', callback.last_answer)
        self.assertEqual(len(store.friend_birthdays(7)), 50)

    async def test_friend_listing_and_delete(self):
        fid = store.add_friend_birthday(7, 'Sam', 3, 3, True)
        listing = self.msg(ui.BTN_FRIENDS)
        await main.friends_entry(listing, self.state)
        self.assertIn('Sam', listing.last_answer)

        delete = self.cb(f'friend:delete:{fid}')
        await main.friend_delete(delete)
        self.assertEqual(store.friend_birthdays(7), [])
        self.assertIn('حذف شد', delete.last_answer)

    async def test_friend_delete_unknown_id(self):
        callback = self.cb('friend:delete:999')
        await main.friend_delete(callback)
        self.assertIn('پیدا نشد', callback.last_answer)

    async def test_friend_delete_invalid_id(self):
        callback = self.cb('friend:delete:abc')
        await main.friend_delete(callback)
        self.assertTrue(callback.answers[-1]['show_alert'])

    async def test_friend_delete_prompts_for_confirmation_first(self):
        fid = store.add_friend_birthday(7, 'Sam', 3, 3, True)
        prompt = self.cb(f'friend:del:{fid}:0')
        await main.friend_delete_prompt(prompt)
        self.assertIn('حذف شود؟', prompt.message.last_edit)
        self.assertEqual(len(store.friend_birthdays(7)), 1)
        datas = [b.callback_data for row in prompt.message.edits[-1]['reply_markup'].inline_keyboard for b in row]
        self.assertIn(f'friend:delete:{fid}:0', datas)
        self.assertIn('friend:list:0', datas)

    async def test_friend_delete_prompt_for_unknown_friend(self):
        prompt = self.cb('friend:del:999:0')
        await main.friend_delete_prompt(prompt)
        self.assertTrue(prompt.answers[-1]['show_alert'])

    async def test_friend_reminder_toggle(self):
        fid = store.add_friend_birthday(7, 'Sam', 3, 3, True)
        toggle = self.cb(f'friend:toggle:{fid}:0')
        await main.friend_toggle(toggle)
        self.assertEqual(store.friend_birthday(7, fid)['notification'], 0)
        await main.friend_toggle(self.cb(f'friend:toggle:{fid}:0'))
        self.assertEqual(store.friend_birthday(7, fid)['notification'], 1)

    async def test_friend_toggle_unknown_friend_keeps_listing(self):
        toggle = self.cb('friend:toggle:999:0')
        await main.friend_toggle(toggle)
        self.assertTrue(toggle.answers[-1]['show_alert'])

    async def test_friend_toggle_malformed_reference(self):
        toggle = self.cb('friend:toggle:abc')
        await main.friend_toggle(toggle)
        self.assertTrue(toggle.answers[-1]['show_alert'])

    async def test_friend_listing_paginates_and_keeps_messages_bounded(self):
        for i in range(7):
            store.add_friend_birthday(7, f'Friend{i} ', 2, 1, True)
        first = self.cb('friend:list')
        await main.friend_list(first)
        self.assertIn('Friend0', first.message.last_edit)
        self.assertNotIn('Friend6', first.message.last_edit)
        self.assertIn('صفحه ۱ از ۲', first.message.last_edit)
        self.assertLess(len(first.message.last_edit), 4096)

        second = self.cb('friend:list:5')
        await main.friend_list(second)
        self.assertIn('Friend6', second.message.last_edit)
        self.assertNotIn('Friend0', second.message.last_edit)
        self.assertIn('صفحه ۲ از ۲', second.message.last_edit)

    async def test_friend_listing_clamps_out_of_range_offset(self):
        fid = store.add_friend_birthday(7, 'Only', 2, 1, True)
        callback = self.cb('friend:list:25')
        await main.friend_list(callback)
        self.assertIn('Only', callback.message.last_edit)
        self.assertIn(f'friend:del:{fid}:0', [b.callback_data
                     for row in callback.message.edits[-1]['reply_markup'].inline_keyboard
                     for b in row if b.callback_data])

    async def test_friend_reference_parser(self):
        self.assertEqual(main.parse_friend_reference('friend:delete:12:5'), (12, 5))
        self.assertEqual(main.parse_friend_reference('friend:delete:12'), (12, 0))
        self.assertEqual(main.parse_friend_reference('friend:delete:12:zz'), (12, 0))
        self.assertIsNone(main.parse_friend_reference('friend:delete'))
        self.assertIsNone(main.parse_friend_reference('friend:delete:abc'))

    # --- date converter mini app ------------------------------------------
    async def test_date_converter_guides_when_webapp_missing(self):
        message = self.msg(ui.BTN_DATE_CONVERTER)
        await main.date_converter_entry(message)
        self.assertIn('WEBAPP_URL', message.last_answer)
        first = message.answers[-1]['reply_markup'].inline_keyboard[0][0]
        self.assertEqual(first.callback_data, 'date:setup')

    async def test_date_converter_opens_webapp_when_configured(self):
        saved = config.WEBAPP_URL
        config.WEBAPP_URL = 'https://example.com/app'
        try:
            message = self.msg(ui.BTN_DATE_CONVERTER)
            await main.date_converter_entry(message)
            self.assertNotIn('WEBAPP_URL', message.last_answer)
            keyboard = message.answers[-1]['reply_markup']
            button = keyboard.inline_keyboard[0][0]
            self.assertEqual(button.web_app.url, 'https://example.com/app')
        finally:
            config.WEBAPP_URL = saved

    async def test_date_setup_shows_alert(self):
        callback = self.cb('date:setup')
        await main.date_converter_setup(callback)
        self.assertTrue(callback.answers[-1]['show_alert'])

    async def test_mini_app_saves_sender_month_day_and_preserves_notification_choice(self):
        store.update_user(7, month=1, day=1, notification=0)
        message = self.msg(None)
        message.web_app_data = SimpleNamespace(data='{"action":"save_birthday","calendar":"solar_hijri","year":1403,"month":12,"day":30}', button_text=ui.DATE_CONVERTER_WEBAPP_BUTTON)
        await main.mini_app_data_handler(message, self.bot)
        saved = store.user(7)
        self.assertEqual((saved['month'], saved['day'], saved['notification']), (12, 30, 0))

    async def test_mini_app_rejects_forged_or_malformed_payloads(self):
        invalid = [
            '{"action":"save_birthday","calendar":"solar_hijri","year":1403,"month":12,"day":30,"user_id":999}',
            '{"action":"save_birthday","calendar":"solar_hijri","year":1403,"month":12,"day":30,"day":1}',
            '{"action":"save_birthday","calendar":"solar_hijri","year":1403,"month":12,"day":31}',
            '{"action":"save_birthday","calendar":"solar_hijri","year":1403,"month":12}',
        ]
        for raw in invalid:
            with self.subTest(payload=raw):
                message = self.msg(None)
                message.web_app_data = SimpleNamespace(data=raw, button_text=ui.DATE_CONVERTER_WEBAPP_BUTTON)
                await main.mini_app_data_handler(message, self.bot)
                self.assertEqual((store.user(7)['month'], store.user(7)['day']), (None, None))

    async def test_mini_app_rejects_future_date_and_non_private_message(self):
        message = self.msg(None)
        message.web_app_data = SimpleNamespace(data='{"action":"save_birthday","calendar":"solar_hijri","year":9999,"month":1,"day":1}', button_text=ui.DATE_CONVERTER_WEBAPP_BUTTON)
        await main.mini_app_data_handler(message, self.bot)
        self.assertIsNone(store.user(7)['month'])
        message = self.msg(None)
        message.web_app_data = SimpleNamespace(
            data='{"action":"save_birthday","calendar":"solar_hijri","year":1403,"month":1,"day":1}',
            button_text='A different Web App',
        )
        await main.mini_app_data_handler(message, self.bot)
        self.assertIsNone(store.user(7)['month'])
        message.web_app_data = SimpleNamespace(data=' ' * 4097, button_text=ui.DATE_CONVERTER_WEBAPP_BUTTON)
        await main.mini_app_data_handler(message, self.bot)
        self.assertIsNone(store.user(7)['month'])
        message = self.msg(None)
        message.chat.type = 'group'
        message.web_app_data = SimpleNamespace(data='{"action":"save_birthday","calendar":"solar_hijri","year":1403,"month":1,"day":1}', button_text=ui.DATE_CONVERTER_WEBAPP_BUTTON)
        await main.mini_app_data_handler(message, self.bot)
        self.assertIsNone(store.user(7)['month'])

    async def test_mini_app_accepts_upcoming_birthday_in_current_solar_year(self):
        message = self.msg(None)
        message.web_app_data = SimpleNamespace(
            data=json.dumps({
                'action': 'save_birthday', 'calendar': 'solar_hijri',
                'year': cal.today().year, 'month': 12, 'day': 1,
            }),
            button_text=ui.DATE_CONVERTER_WEBAPP_BUTTON,
        )
        await main.mini_app_data_handler(message, self.bot)
        self.assertEqual((store.user(7)['month'], store.user(7)['day'], store.user(7)['notification']), (12, 1, 1))

    async def test_mini_app_re_enables_notification_after_delete_but_keeps_off_on_edit(self):
        store.update_user(7, birth_year=None, month=None, day=None, notification=0)
        message = self.msg(None)
        message.web_app_data = SimpleNamespace(
            data='{"action":"save_birthday","calendar":"solar_hijri","year":1400,"month":2,"day":3}',
            button_text=ui.DATE_CONVERTER_WEBAPP_BUTTON,
        )
        await main.mini_app_data_handler(message, self.bot)
        self.assertEqual(store.user(7)['notification'], 1)

        store.update_user(7, notification=0)
        await main.mini_app_data_handler(message, self.bot)
        self.assertEqual(store.user(7)['notification'], 0)

    # --- home keyboard -----------------------------------------------------
    async def test_home_keyboard_tracks_registration(self):
        before = [b.text for row in ui.home(7).keyboard for b in row]
        self.assertIn(ui.BTN_REGISTER, before)
        store.update_user(7, month=2, day=2, notification=1)
        after = [b.text for row in ui.home(7).keyboard for b in row]
        self.assertIn(ui.BTN_EDIT, after)
        self.assertIn(ui.BTN_OFF, after)
        self.assertIn(ui.BTN_UNTIL, after)

    async def test_bot_membership_registers_group(self):
        event = SimpleNamespace(
            chat=SimpleNamespace(id=-1005, type='supergroup', title='G', username='g'),
            new_chat_member=SimpleNamespace(status='administrator'),
        )
        await main.bot_membership(event)
        stored = next(g for g in store.groups() if g['id'] == -1005)
        self.assertEqual(stored['bot_status'], 'administrator')

    async def test_bot_membership_ignores_private_chats(self):
        event = SimpleNamespace(
            chat=SimpleNamespace(id=7, type='private', title=None, username=None),
            new_chat_member=SimpleNamespace(status='member'),
        )
        await main.bot_membership(event)
        self.assertEqual(store.groups(), [])

    async def test_ui_emoji_respects_setting(self):
        store.set_setting('custom_emoji', '1')
        markup = ui.emoji('birthday', '🎂')
        self.assertIn('<tg-emoji', markup)
        self.assertIn('🎂', markup)
        store.set_setting('custom_emoji', '0')
        self.assertEqual(ui.emoji('birthday', '🎂'), '')


if __name__ == '__main__':
    import unittest
    unittest.main()
