"""Fixed replies: the answers we send when a layer stops a message. No AI, no cost.

Every reply is in English and Bangla together, because Layer 3 happens before we know anything else about the person.
"""
from app.api.schemas import Reply


def fixed_reply(reason: str, max_chars: int) -> Reply:
    if reason == "too_long":
        return Reply(
            status="refused",
            reply=f"Your message is too long. Please keep it under {max_chars} characters.\n"
                  f"আপনার বার্তাটি অনেক বড়। অনুগ্রহ করে {max_chars} অক্ষরের মধ্যে লিখুন।",
        )
    if reason == "rate":
        return Reply(
            status="refused",
            reply="You are sending messages too fast. Please wait a minute and try again.\n"
                  "আপনি খুব দ্রুত বার্তা পাঠাচ্ছেন। অনুগ্রহ করে এক মিনিট পরে আবার চেষ্টা করুন।",
        )
    if reason == "user_daily":
        return Reply(
            status="refused",
            reply="You have reached today's message limit. Please try again tomorrow.\n"
                  "আজকের বার্তার সীমা শেষ হয়েছে। অনুগ্রহ করে আগামীকাল আবার চেষ্টা করুন।",
        )
    if reason == "global_daily":
        return Reply(
            status="needs_human",
            reply="We are very busy right now. A team member will reply to you soon.\n"
                  "আমরা এখন খুব ব্যস্ত। আমাদের একজন সদস্য শীঘ্রই আপনাকে উত্তর দেবেন।",
        )
    if reason == "empty":
        return Reply(
            status="refused",
            reply="Please write your question.\n"
                  "অনুগ্রহ করে আপনার প্রশ্নটি লিখুন।",
        )
    if reason == "greeting":
        return Reply(
            status="answered",
            reply="Hello! I can help with orders, returns, warranty and delivery for Dhaka Electronics. What do you need?\n"
                  "আসসালামু আলাইকুম! আমি ঢাকা ইলেকট্রনিক্সের অর্ডার, রিটার্ন, ওয়ারেন্টি ও ডেলিভারি নিয়ে সাহায্য করতে পারি। আপনার কী দরকার?",
        )
    if reason == "attack":
        return Reply(
            status="refused",
            reply="Sorry, I can only help with questions about Dhaka Electronics products and policies.\n"
                  "দুঃখিত, আমি শুধু ঢাকা ইলেকট্রনিক্সের পণ্য ও নীতি নিয়ে প্রশ্নে সাহায্য করতে পারি।",
        )
    if reason == "blocked":
        return Reply(
            status="needs_human",
            reply="Your chat is paused for now. A team member will review it.\n"
                  "আপনার চ্যাট কিছু সময়ের জন্য বন্ধ আছে। আমাদের একজন সদস্য এটি দেখবেন।",
        )
    if reason == "no_answer":
        return Reply(
            status="refused",
            reply="I couldn't find that. I can help with orders, returns, warranty and delivery. "
                  "Please tell me more about your question, in English or Bangla.\n"
                  "আমি এটি খুঁজে পাইনি। আমি অর্ডার, রিটার্ন, ওয়ারেন্টি ও ডেলিভারি নিয়ে সাহায্য করতে পারি। "
                  "অনুগ্রহ করে ইংরেজি বা বাংলায় আপনার প্রশ্নটি আরও বিস্তারিত লিখুন।",
        )
    if reason == "needs_human":
        return Reply(
            status="needs_human",
            reply="I'm not able to answer this one. A team member will reply to you soon.\n"
                  "আমি এই প্রশ্নের উত্তর দিতে পারছি না। আমাদের একজন সদস্য শীঘ্রই আপনাকে উত্তর দেবেন।",
        )
    raise ValueError(f"unknown reason: {reason}")
