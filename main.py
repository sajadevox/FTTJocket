import os
import logging
import re
import tempfile
from pathlib import Path
import zipfile

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, filters
)

# إعداد اللوغ
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

# ====== إعدادات عامة ======
ADMIN_ID = 6600885643
TEMP_ROOT = "temp"
os.makedirs(TEMP_ROOT, exist_ok=True)

# ضع توكن البوت هنا أو استخدم متغير بيئة:
# Linux/VPS: export BOT_TOKEN="xxxxx"
# Windows PowerShell: setx BOT_TOKEN "xxxxx"

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN not found")

# مراحل المحادثة
(CHOOSE_MAIN_CATEGORY, CHOOSE_SUB_CATEGORY, RECEIVE_PHOTO,
 GET_ZIP_NAME, CLEAR_CATEGORY, TIME_CALC) = range(6)

# بيانات المستخدمين
user_data = {}
seen_users = set()

# الفئات
HANDOVER_CATEGORIES = {
    'sticker_drop_cable': 'ستيكر دروب كيبل',
    'prepared_cover': 'غطاء مجهز',
    'foundation_low_high': 'فاونديشن منخفض و مرتفع',
    'drop_hole_non_spec': 'فتحة دروب مخالفة للمواصفات',
    'near_electric_pole': 'قرب عامود كهرباء',
    'tilted_pole': 'عامود مائل',
    'upper_nuts_washers': 'نتات و واشرات علوية',
    'pole_finishing': 'انهائات عامود',
    'debris_around_pole': 'مخلفات حول العامود',
    'handhole_screw': 'برغي هاندهول',
    'handhole_finishing': 'انهائات هاندهول',
    'elevated_handhole': 'هاندهول مرتفع',
    'vat_distance_after_cut': 'مسافة فات بعد القص',
    'vat_distance': 'مسافة فات',
    'foundation_damage': 'ضرر فاونديشن',
    'damaged_cabin_cover': 'غطاء الكابينة متضرر',
    'misc_photos': 'صور منوعة',
    'otdr_total_loss': 'OTDR توتل لوز',
    'main_fat': 'MAIN FAT',
    'expansion_fat': 'Expansion FAT',
    'files': 'ملفات'
}

PERIODIC_CATEGORIES = {
    '1.1': '1.1- دكت الكيبلات الضوئية غير ظاهر ضمن المسار',
    '2.1': '2.1- لا يوجد ضرر بالاعمدة يستوجب استبدال العامود و لا يوجد ستد بدون برغي مع واشر في قاعدة العامود',
    '2.2': '2.2- الغطاء المعدني المغلون للهاندهولة لا يحتوي على ضرر و مثبت بصورة جيدة بواسطة أربع براغي بالصبة الكونكريتية',
    '2.3': '2.3- الصبة الكونكريتية للعمود لا تحتوي على أي ضرر يوثر على استقراية العمود و الكيبلات الضوئية المارة خليه',
    '2.4': '2.4- في حالة وجود ال U-guard يجب ان لا توجد رخاوة في تثبيت كل من ال U-guard و -S TYPE للعمود و الكيبل تري Cable tray مثبت بشكل محكم و لا يحتوي على أجزاء يظهر منها الكيبل و يجب أن لا يوجد ضرر في كل منهما.',
    '2.5': '2.5- لا توجد حفر حول قاعدة العامود وهاندهولة العامود ظاهرة بشكل يسهل معه اعمال الصيانة.',
    '2.6': '2.6- لا يوجد أي تماس بين العمود و أسلاك الكهرباء الوطنية او المولدة يستوجب العزل او الابعاد.',
    '2.7': '2.7- رمز FAT موجود بوضوح على صندوق',
    '2.8': '2.8- لاتوجد كيبلات مكشوفة خارج الهاندهولة الخاصة بالعامود',
    '3.1': '3.1- غطاء الهاندهول مغلق بأحكام (وباستخدام البراغي في حال PVC)',
    '3.2': '3.2- غطاء الهاندهول ظاهر وغير مدفون ولا يحتوي على فتحات كبيرة ناتجه عن التكسر.',
    '3.3': '3.3- جسم الهاندهول مدفون ضمن مستوى الأرض الطبيعية والمنطقة المحيطة نظيفة والانهاءات حول الغطاء مطابقة للمواصفات',
    '3.4': '3.4- لاتوجد كيبلات مكشوفة خارج الهاندهولة',
    '4.1': '4.1- جسم الكابينة او القاعدة الكونكريتية بدون اضرار تستوجب الاستبدال او التصليح',
    '4.2': '4.2- الرمز التعريفي الخاص بالكابينة واضح',
    '4.3': '4.3- غطاء هاندهولة الكابينة مثبت بشكل صحيح وبدون اضرار تستوجب الاستبدال',
    '4.4': '4.4- لاتوجد ازبال او انقاض قرب الكابينة تستوجب الازالة',
    '4.5': '4.5- باب الكابينة مقفل بقفل الكابينة او قفل تعويضي ولاتوجد فتحات بعد غلق باب الكابينة بشكل كامل.',
    '4.6': '4.6- لاتوجد كيبلات مكشوفة خارج الهاندهولة الخاصة بالكابينة',
    '5.1': '5.1 بوابة صندوق التوزيع',
    '5.2': '5.2 وجود أطوال كيبـل إضافية (للمستخدمين) متروكة على العمود',
    '5.3': '5.3 تجاوزات على العمود (مثل كاميرات، إعلانات، أو أي إضافات غير مصرح بها)',
    '5.4': '5.4 تركيب FAT بطريقة غير نظامية و بدون علم الطرف الأول',
    '5.5': '5.5 استخدام الملحقات المناسبة و تركيب كابل المستخدم النهائي حسب مواصفات الدزاين'
}

CATEGORY_NAMES = {**HANDOVER_CATEGORIES, **PERIODIC_CATEGORIES, 'time_calc': 'حساب الوقت'}
MAIN_FOR_CATEGORY = {}
for k in HANDOVER_CATEGORIES:
    MAIN_FOR_CATEGORY[k] = 'Handover&Civil'
for k in PERIODIC_CATEGORIES:
    MAIN_FOR_CATEGORY[k] = 'Periodic'


# ====== أدوات مساعدة ======
def sanitize_folder(name: str) -> str:
    return re.sub(r'[\<>\:"\/\\|?*\x00-\x1f]', '_', name.strip()) or "Archive"


def safe_rmtree(path: str):
    if not os.path.exists(path):
        return
    path_obj = Path(path)
    try:
        for item in path_obj.rglob("*"):
            try:
                if item.is_file() or item.is_symlink():
                    item.unlink(missing_ok=True)
                elif item.is_dir():
                    item.rmdir()
            except:
                pass
        path_obj.rmdir()
    except:
        try:
            for root, dirs, files in os.walk(path, topdown=False):
                for f in files:
                    os.unlink(os.path.join(root, f))
                for d in dirs:
                    os.rmdir(os.path.join(root, d))
            os.rmdir(path)
        except:
            pass


def cleanup_temp_folder():
    if os.path.exists(TEMP_ROOT):
        print("جاري تنظيف مجلد temp من المجلدات القديمة...")
        for item in os.listdir(TEMP_ROOT):
            item_path = os.path.join(TEMP_ROOT, item)
            try:
                if os.path.isdir(item_path):
                    safe_rmtree(item_path)
                    print(f"تم حذف مجلد قديم: {item_path}")
            except Exception as e:
                print(f"فشل حذف {item_path}: {e}")
        print("انتهى التنظيف التلقائي لمجلد temp.")


async def send_main_menu(update: Update):
    keyboard = [
        [InlineKeyboardButton("Handover&Civil", callback_data='main_handover')],
        [InlineKeyboardButton("Periodic", callback_data='main_periodic')],
        [InlineKeyboardButton("حساب الوقت", callback_data='time_calc')],
    ]
    await update.message.reply_text('اختر القائمة الرئيسية:', reply_markup=InlineKeyboardMarkup(keyboard))


async def send_main_menu_from_query(query):
    keyboard = [
        [InlineKeyboardButton("Handover&Civil", callback_data='main_handover')],
        [InlineKeyboardButton("Periodic", callback_data='main_periodic')],
        [InlineKeyboardButton("حساب الوقت", callback_data='time_calc')],
    ]
    await query.message.reply_text('اختر القائمة الرئيسية:', reply_markup=InlineKeyboardMarkup(keyboard))


# ====== المعالجات ======

async def start(update: Update, context):
    """ /start يبدأ جلسة جديدة (يمسح السابقة) """
    user = update.message.from_user
    user_id = user.id

    # إعلام الأدمن
    try:
        user_info_text = (
            f"مستخدم استخدم البوت:\n"
            f"اسم: {user.full_name}\n"
            f"يوزر: @{user.username or 'لا يوجد'}\n"
            f"ID: {user_id}\n"
            f"لغة: {user.language_code or 'غير معروف'}\n"
            f"هل بوت: {'نعم' if user.is_bot else 'لا'}"
        )
        await context.bot.send_message(ADMIN_ID, user_info_text)
    except:
        pass

    # مسح أي جلسة سابقة لهذا المستخدم
    if user_id in user_data:
        try:
            if os.path.exists(user_data[user_id].get('temp_dir', '')):
                safe_rmtree(user_data[user_id]['temp_dir'])
        except:
            pass
        del user_data[user_id]

    # إنشاء جلسة جديدة
    user_data[user_id] = {'categories': {}, 'message_ids': {}, 'live_status': {}}
    user_data[user_id]['temp_dir'] = os.path.join(TEMP_ROOT, str(user_id))
    os.makedirs(user_data[user_id]['temp_dir'], exist_ok=True)

    await send_main_menu(update)
    return CHOOSE_MAIN_CATEGORY


async def main_button(update: Update, context):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = query.from_user.id

    if user_id not in user_data:
        user_data[user_id] = {'categories': {}, 'message_ids': {}, 'live_status': {}}
        user_data[user_id]['temp_dir'] = os.path.join(TEMP_ROOT, str(user_id))
        os.makedirs(user_data[user_id]['temp_dir'], exist_ok=True)

    if data == 'time_calc':
        user_data[user_id]['current_category'] = 'time_calc'
        await query.message.reply_text(
            'أرسل تاريخ البداية والنهاية (سطر لكل واحد):\nمثال:\n17-7-2025 4:00 pm\n17-8-2025 12:00 am\n\n'
            '📌 أوامر:\n/back للرجوع للقائمة الرئيسية\n/cancel للإلغاء'
        )
        return TIME_CALC

    user_data[user_id]['current_main'] = 'Handover&Civil' if data == 'main_handover' else 'Periodic'
    cats = HANDOVER_CATEGORIES if data == 'main_handover' else PERIODIC_CATEGORIES
    keyboard = [[InlineKeyboardButton(v, callback_data=k)] for k, v in cats.items()]
    await query.message.reply_text('اختر الفرعية:', reply_markup=InlineKeyboardMarkup(keyboard))
    return CHOOSE_SUB_CATEGORY


async def sub_button(update: Update, context):
    query = update.callback_query
    await query.answer()
    cat = query.data
    user_id = query.from_user.id

    user_data[user_id]['current_category'] = cat
    user_data[user_id]['categories'].setdefault(cat, [])

    # لا نصفر live_status حتى إذا رجع للقائمة يكمل يعدّل نفس رسالة اللايف
    user_data[user_id].setdefault('live_status', {})
    user_data[user_id]['live_status'].setdefault(cat, None)

    text = (
        f"✅ تم اختيار: {CATEGORY_NAMES[cat]}\n"
        f"📩 أرسل الصور/الملفات الآن.\n\n"
        f"📌 الأوامر المتاحة:\n"
        f"/ok - تبديل القائمة الفرعية\n"
        f"/back - الرجوع للقائمة الرئيسية\n"
        f"/done - ضغط وإرسال ZIP\n"
        f"/clear - مسح قائمة معينة\n"
        f"/cancel - إلغاء وحذف كل البيانات الحالية\n"
    )
    await query.message.reply_text(text)
    return RECEIVE_PHOTO


async def back(update: Update, context):
    """ /back يرجع للقائمة الرئيسية بدون حذف البيانات """
    if update.message:
        await send_main_menu(update)
        return CHOOSE_MAIN_CATEGORY

    if update.callback_query:
        await send_main_menu_from_query(update.callback_query)
        return CHOOSE_MAIN_CATEGORY

    return CHOOSE_MAIN_CATEGORY


async def ok(update: Update, context):
    user_id = update.message.from_user.id
    current_main = user_data.get(user_id, {}).get('current_main')
    if not current_main:
        await update.message.reply_text("حدث خطأ، ابدأ من جديد بـ /start")
        return ConversationHandler.END

    cats = HANDOVER_CATEGORIES if current_main == 'Handover&Civil' else PERIODIC_CATEGORIES
    keyboard = [[InlineKeyboardButton(v, callback_data=k)] for k, v in cats.items()]
    await update.message.reply_text('اختر الفرعية:', reply_markup=InlineKeyboardMarkup(keyboard))
    return CHOOSE_SUB_CATEGORY


async def cancel(update: Update, context):
    user_id = update.message.from_user.id
    if user_id in user_data:
        try:
            if os.path.exists(user_data[user_id].get('temp_dir', '')):
                safe_rmtree(user_data[user_id]['temp_dir'])
        except:
            pass
        del user_data[user_id]

    if update.message:
        await update.message.reply_text("✅ تم الإلغاء وحذف كل البيانات الحالية.\nابدأ من جديد بـ /start")
    elif update.callback_query:
        await update.callback_query.message.reply_text("✅ تم الإلغاء وحذف كل البيانات الحالية.\nابدأ من جديد بـ /start")
    return ConversationHandler.END


async def clear(update: Update, context):
    user_id = update.message.from_user.id
    if user_id not in user_data:
        await update.message.reply_text("لا توجد جلسة. ابدأ بـ /start")
        return ConversationHandler.END

    keyboard = []
    for cat, files in user_data[user_id]['categories'].items():
        if files:
            keyboard.append([InlineKeyboardButton(CATEGORY_NAMES.get(cat, cat), callback_data=f"clear_{cat}")])

    if not keyboard:
        await update.message.reply_text("لا توجد ملفات للمسح!")
        return RECEIVE_PHOTO

    await update.message.reply_text("اختر القائمة للمسح:", reply_markup=InlineKeyboardMarkup(keyboard))
    return CLEAR_CATEGORY


async def clear_category(update: Update, context):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    cat = query.data.replace("clear_", "")

    if user_id not in user_data:
        await query.message.reply_text("لا توجد جلسة. ابدأ بـ /start")
        return ConversationHandler.END

    if cat in user_data[user_id]['categories']:
        for _, p in user_data[user_id]['categories'][cat]:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except:
                pass
        user_data[user_id]['categories'][cat] = []

    # صفّر رسالة اللايف للقائمة الممسوحة
    user_data[user_id].setdefault('live_status', {})
    user_data[user_id]['live_status'][cat] = None

    await query.message.reply_text(f"تم مسح {CATEGORY_NAMES.get(cat, cat)}")
    return RECEIVE_PHOTO


# ====== رفع الصور (Live Count) ======
async def photo_handler(update: Update, context):
    user_id = update.message.from_user.id
    if user_id not in user_data or 'current_category' not in user_data[user_id]:
        return RECEIVE_PHOTO

    cat = user_data[user_id]['current_category']
    caption = update.message.caption or ""
    dir_path = os.path.join(user_data[user_id]['temp_dir'], cat)
    os.makedirs(dir_path, exist_ok=True)

    saved_count = 0
    if update.message.photo:
        photo = update.message.photo[-1]  # الأكبر
        photo_file = await photo.get_file()
        file_bytes = await photo_file.download_as_bytearray()

        if not file_bytes or len(file_bytes) < 100:
            return RECEIVE_PHOTO

        first_line = caption.strip().splitlines()[0].strip().upper() if caption.strip() else ""

        if first_line:
            name = f"{first_line}.jpg"
        else:
            # حساب الرقم التسلسلي التالي بدون فجوات
            cat_files = user_data[user_id]['categories'].get(cat, [])
            max_num = 0
            for n, _ in cat_files:
                if n.lower().startswith("photo_") and n.endswith(".jpg"):
                    try:
                        num = int(n[6:-4])
                        if num > max_num:
                            max_num = num
                    except:
                        pass
            name = f"photo_{max_num + 1}.jpg"

        if any(n == name for n, _ in user_data[user_id]['categories'].get(cat, [])):
            display_name = first_line if first_line else name.replace('.jpg', '')
            await update.message.reply_text(f"الاسم {display_name} موجود بالفعل في هذه القائمة!")
            return RECEIVE_PHOTO

        path = os.path.join(dir_path, name)
        with open(path, "wb") as f:
            f.write(file_bytes)

        user_data[user_id]['categories'].setdefault(cat, []).append((name, path))
        user_data[user_id]['message_ids'][update.message.message_id] = (cat, name, path)
        saved_count += 1

    if saved_count > 0:
        chat_id = update.effective_chat.id
        total_in_cat = len(user_data[user_id]['categories'].get(cat, []))
        text = f"تم حفظ {total_in_cat} صورة في القائمة {CATEGORY_NAMES[cat]}"

        user_data[user_id].setdefault('live_status', {})
        status_msg_id = user_data[user_id]['live_status'].get(cat)

        if not status_msg_id:
            msg = await update.message.reply_text(text)
            user_data[user_id]['live_status'][cat] = msg.message_id
        else:
            try:
                await context.bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=status_msg_id,
                    text=text
                )
            except Exception:
                msg = await update.message.reply_text(text)
                user_data[user_id]['live_status'][cat] = msg.message_id

    return RECEIVE_PHOTO


async def document_handler(update: Update, context):
    user_id = update.message.from_user.id
    if user_id not in user_data:
        await update.message.reply_text("ابدأ من جديد بـ /start")
        return ConversationHandler.END

    if user_data[user_id].get('current_category') != 'files':
        await update.message.reply_text("هذه القائمة للصور فقط. اختر 'ملفات' لرفع ملفات.")
        return RECEIVE_PHOTO
    return RECEIVE_PHOTO


# ====== ZIP ======
async def create_and_send_zip(update: Update, context, root_folder: str, user_id: int):
    chat_id = update.effective_chat.id
    root_folder = sanitize_folder(root_folder).strip() or "Archive"
    zip_name = f"{root_folder}.zip"
    zip_path = tempfile.NamedTemporaryFile(delete=False, suffix='.zip').name

    await context.bot.send_message(chat_id=chat_id, text='جاري إنشاء الملف المضغوط...')

    total_files = 0
    try:
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for category, files in user_data[user_id]['categories'].items():
                if not files or category not in MAIN_FOR_CATEGORY:
                    continue

                main_name = MAIN_FOR_CATEGORY[category]
                sub_name_raw = CATEGORY_NAMES.get(category, category)
                sub_name = re.sub(r'[\<>\:"\/\\|?*\x00-\x1f]', '_', sub_name_raw)

                for file_name, file_path in files:
                    if os.path.exists(file_path) and os.path.getsize(file_path) > 1000:
                        arcname = f"{main_name}/{sub_name}/{file_name}"
                        zf.write(file_path, arcname)
                        total_files += 1

        if total_files == 0:
            await context.bot.send_message(chat_id=chat_id, text="لا توجد صور صالحة!")
            os.remove(zip_path)
            return GET_ZIP_NAME

    except Exception as e:
        logger.error(f"ZIP Error: {e}")
        await context.bot.send_message(chat_id=chat_id, text="فشل الضغط، جرب تاني.")
        if os.path.exists(zip_path):
            os.remove(zip_path)
        return GET_ZIP_NAME

    try:
        with open(zip_path, 'rb') as f:
            await context.bot.send_document(chat_id=chat_id, document=f, filename=zip_name)
    except Exception as e:
        logger.error(f"Send ZIP Error: {e}")
        await context.bot.send_message(chat_id=chat_id, text="فشل الإرسال.")
        os.remove(zip_path)
        return GET_ZIP_NAME

    os.remove(zip_path)

    try:
        if os.path.exists(user_data[user_id].get('temp_dir', '')):
            safe_rmtree(user_data[user_id]['temp_dir'])
    except:
        pass

    if user_id in user_data:
        del user_data[user_id]

    await context.bot.send_message(
        chat_id=chat_id,
        text='تم الإرسال بنجاح! كل البيانات حُذفت.\nابدأ من جديد بـ /start'
    )
    return ConversationHandler.END


async def done(update: Update, context):
    user_id = update.message.from_user.id
    if user_id not in user_data:
        await update.message.reply_text("لا توجد جلسة. ابدأ بـ /start")
        return ConversationHandler.END

    await update.message.reply_text("أدخل اسم المجلد/الملف المضغوط:")
    return GET_ZIP_NAME


async def get_zip_name(update: Update, context):
    user_id = update.message.from_user.id
    if user_id not in user_data:
        await update.message.reply_text("لا توجد جلسة. ابدأ بـ /start")
        return ConversationHandler.END

    name = (update.message.text or "").strip()
    return await create_and_send_zip(update, context, name, user_id)


# ====== TIME CALC (Placeholder async بدل lambda) ======
async def time_calc_placeholder(update: Update, context):
    await update.message.reply_text("حساب الوقت غير مكتمل بعد")


# ====== MAIN ======
def main():
    cleanup_temp_folder()

    # ✅ هذا هو التصحيح المهم: لا تفحص توكنك الحقيقي، فقط افحص placeholder
    if not BOT_TOKEN or BOT_TOKEN == "PUT_YOUR_BOT_TOKEN_HERE":
        print("❌ ضع BOT_TOKEN صحيح داخل المتغير أو كـ ENV.")
        return

    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CommandHandler("clear", clear),
        ],
        states={
            CHOOSE_MAIN_CATEGORY: [
                CallbackQueryHandler(main_button, pattern="^(main_handover|main_periodic|time_calc)$"),
                CommandHandler("cancel", cancel),
            ],
            CHOOSE_SUB_CATEGORY: [
                CallbackQueryHandler(sub_button),
                CommandHandler("back", back),
                CommandHandler("cancel", cancel),
                CommandHandler("done", done),
            ],
            RECEIVE_PHOTO: [
                MessageHandler(filters.PHOTO, photo_handler),
                MessageHandler(filters.Document.ALL, document_handler),
                CommandHandler("done", done),
                CommandHandler("ok", ok),
                CommandHandler("back", back),
                CommandHandler("clear", clear),
                CommandHandler("cancel", cancel),
            ],
            GET_ZIP_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_zip_name),
                CommandHandler("cancel", cancel),
                CommandHandler("back", back),
            ],
            CLEAR_CATEGORY: [
                CallbackQueryHandler(clear_category, pattern="^clear_"),
                CommandHandler("cancel", cancel),
                CommandHandler("back", back),
                CommandHandler("done", done),
            ],
            TIME_CALC: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, time_calc_placeholder),
                CommandHandler("back", back),
                CommandHandler("cancel", cancel),
                CommandHandler("done", done),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(conv)

    print("✅ البوت شغال الآن...")
    app.run_polling()


if __name__ == "__main__":
    main()