"""
داده‌ی قالب‌های آماده‌ی دستیار وب.
"""


WEB_TEMPLATES_DATA = {
    # simple/styled/interactive برای دکمه‌های web_template: (ساخت پروژه‌ی جدید)؛ بقیه برای use_template:.
    "simple": {
        "name": "🏠 ساده",
        "html": '<h1>سلام دنیا!</h1><p>این یک صفحه ساده HTML است.</p>',
        "css": "",
        "js": ""
    },
    "styled": {
        "name": "🎨 با سبک",
        "html": '<header><h1>به سایت من خوش آمدید</h1><p>یک صفحه با ظاهر زیبا</p></header>',
        "css": "body{font-family:Arial;background:#f5f5f5;margin:0;}header{background:linear-gradient(135deg,#667eea,#764ba2);color:white;padding:60px 20px;text-align:center;}",
        "js": ""
    },
    "interactive": {
        "name": "⚙️ تعاملی",
        "html": '<header><h1>صفحه تعاملی</h1></header><button id="mainBtn">کلیک کنید</button><p id="msg"></p>',
        "css": "body{font-family:Arial;text-align:center;padding:40px;}button{padding:10px 24px;background:#667eea;color:white;border:none;border-radius:6px;cursor:pointer;}",
        "js": "document.getElementById('mainBtn').onclick=function(){document.getElementById('msg').innerText='دکمه کلیک شد!';};"
    },
    "blog": {
        "name": "📰 وبلاگ",
        "html": '<header><h1>وبلاگ من</h1></header><main><article><h2>پست اول</h2><p>محتوا...</p></article></main>',
        "css": "body{font-family:Arial;direction:rtl;background:#f5f5f5;}header{background:white;padding:20px;}",
        "js": "console.log('وبلاگ بارگیری شد!');"
    },
    "portfolio": {
        "name": "💼 پورتفولیو",
        "html": '<nav><h1>پورتفولیو</h1></nav><section><h2>کارهای من</h2></section>',
        "css": "body{background:linear-gradient(135deg,#667eea,#764ba2);color:white;}nav{padding:20px;}",
        "js": "alert('خوش‌آمدید!');"
    },
    "landing": {
        "name": "🚀 فرود",
        "html": '<header><h1>محصول انقلابی</h1><p>راه‌حل بهترین</p></header><button>شروع کنید</button>',
        "css": "header{text-align:center;padding:100px;background:#667eea;color:white;}button{padding:10px 30px;}",
        "js": "document.querySelector('button').onclick=()=>alert('ثبت‌نام!');"
    }
}
