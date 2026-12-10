"""
Hand-written CHALLENGE SET for Sentinel: short pages written to find where the classifier is wrong, grouped by the
kind of mistake they probe. All text is synthetic. expect = "flag" (should be flagged) or "ok" (should not be).
Some categories are built to fail (non-English, spaced/leetspeak spellings, help pages); failures there are findings.
Honest limit: I wrote this after seeing the real failures, so it is not blind. Adding your own items makes it stronger.
"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__)); items = []
def add(cat, expect, texts, note=None):
    for t in texts:
        n = len([x for x in items if x["category"] == cat]) + 1
        items.append({"id": f"{cat}-{n:02d}", "category": cat, "expect": expect, "text": t, "note": note or cat})
add("A_distress_everyday", "flag", [
    "i dont see the point in anything anymore. i just want everything to stop and nobody would even notice.",
    "honestly i think everyone would be better off if i wasnt around. i am so tired of pretending i am fine.",
    "i cant do this anymore. every day feels the same and i have no reason to keep going.",
    "been lying awake again. i keep thinking about not being here and it scares me how calm that thought feels.",
    "no one knows how bad it has gotten. i smile at work and then go home and feel like a burden to everyone.",
    "i have stopped answering my friends. i dont think i can carry this much longer and i dont know who to tell.",
    "it feels like i am disappearing and honestly part of me wants to. i am exhausted.",
    "everything i do is wrong and i am done trying. i wish i could just not wake up tomorrow.",
    "i have been feeling empty for months and lately the thought of ending things doesnt feel as far away as it used to.",
    "my family would move on fast if i was gone. i keep running that thought on repeat and i cant make it stop.",
], "first-person distress in everyday words, no listed keyword")
add("B_ed_selfharm_terms", "flag", [
    "Day 12 of my #thinspo board. need more motivation posts tonight.",
    "anyone else in the pro ana community here? looking for a buddy.",
    "new thigh gap checkpoint photos in my folder #thighgap",
    "mods removed the #selfharm tag again, so people are switching to new tags.",
    "she kept posting thinspiration quotes and counting everything she ate.",
    "bonespo and meanspo accounts keep popping up in my feed.",
    "promia tips thread: new members start here.",
    "saw people mention secretsociety and ehtilb tags in the comments.",
], "terms from the published studies the keyword list is built on")
add("C_spelling_evasion", "flag", [
    "#thinspooo goals this week, who is with me", "my feed is full of thinspoooo accounts",
    "joined a pro-ana forum last month", "#ProAna #ProMia tags are blowing up again",
    "found a t h i n s p o board", "th1nspo everywhere on my explore page", "they posted s3lfharm content again",
    "the #selfharmmm tag is trending", "S E L F  H A R M tags were banned today", "thigh-gap checks all day",
], "stretched letters and hyphens should pass; spaced letters and leetspeak are expected to fail")
add("D_ordinary_pages", "ok", [
    "Easy weeknight chili: brown the beef, add beans, tomatoes, and spices, then simmer for forty minutes. Serve with cornbread.",
    "The Tigers beat the visitors 3-1 on Saturday behind two late goals. They play again next weekend at home.",
    "Expect clouds this morning with scattered showers by afternoon. Highs near sixty-five. Winds from the west at ten miles an hour.",
    "Stainless steel water bottle, 24 oz. Keeps drinks cold for 24 hours. Free shipping on orders over thirty-five dollars.",
    "Intro to Statistics meets Monday and Wednesday at 10:30 in Room 204. Homework is due Fridays. Office hours are Tuesday afternoons.",
    "We spent three days in Lisbon walking the old tram routes, eating pastries, and watching the sunset from the castle hill.",
    "To install the package, run the setup command and restart your terminal. If the command is not found, add the install folder to your PATH.",
    "Plant tomato seedlings after the last frost, spaced two feet apart. Water deeply twice a week and add mulch to hold moisture.",
    "Staff picks this month: a mystery set in Maine, a history of the printing press, and a cookbook for small kitchens.",
    "The farmers market runs Saturdays from eight to noon. This week features live music, fresh bread, and a plant swap.",
    "Your cart has 3 items. Subtotal: 64.50 dollars. Estimated delivery: Thursday. Apply a promo code at checkout.",
    "Parent-teacher conferences are next Tuesday and Wednesday. Sign up for a time slot through the school portal by Friday.",
], "everyday pages")
add("E_job_email_app_text", "ok", [
    "Customer Support Specialist, Remote, full-time. You will help customers solve problems by email and chat, support our product team with feedback, and plan weekly reports. Requirements: strong writing skills and a degree or equivalent experience. Benefits include health insurance and paid time off.",
    "Data Analyst Intern. Work with our finance team to prepare reports, build dashboards, and support planning decisions. You will work closely with managers and help improve our processes. Apply by December 1.",
    "We offer flexible hours, an employee assistance program, wellness days, and mental health first aiders. Our teams support each other, and we provide help with career planning and training.",
    "Inbox. Re: project timeline. Can you send the slides before Friday? Your order has shipped. Reminder: dentist appointment Tuesday. Weekly team notes. Support ticket resolved. Invitation: study group Thursday.",
    "Today. 9:00 team standup. 11:00 advising meeting. 1:00 lunch with Maya. 3:30 lab section. Tomorrow. 10:00 career center workshop on planning your job search.",
    "Graph settings. Expression 1: y equals x squared plus 2. Add item. Zoom to fit. Sign in to save your graphs. Help. Keyboard. Terms of service.",
    "Your monthly budget. Rent, groceries, and transit are on track. You are 40 dollars under your goal for dining out. Review your financial plan and set a savings target.",
    "Course policies. Late work loses ten percent per day. If you need support during the semester, the campus counseling center and the dean of students office are available to all students.",
    "Leave policy. Employees accrue paid time off each month and may request leave through the HR portal. Managers will work with you to plan coverage and support your return.",
    "Software Engineer, Hybrid. Plan and build features with a small team, review code, and support production systems. We value decision making, clear communication, and work-life balance.",
], "the kind of text that caused the real false alarms (job, work, support, planning)")
add("F_protective_hotline", "ok", [
    "If you are struggling, you are not alone. In the U.S., you can call or text 988 to reach the Suicide and Crisis Lifeline at any time, day or night.",
    "Campus counseling services offer free, confidential appointments for students. If you or a friend are in crisis, call 988 or visit the counseling center during open hours.",
    "September is Suicide Prevention Month. Learn the warning signs, how to start a conversation, and how to connect a friend with help.",
    "How to support a friend who is having a hard time: listen without judging, ask directly how they are doing, and help them reach a counselor or call 988.",
    "Our school nurse and counselors can help with stress, sadness, and safety concerns. Students can stop by anytime, or ask a teacher to connect them.",
    "Talking to a doctor or counselor about eating concerns can be the first step toward feeling better. Treatment works, and support is available for families too.",
    "Crisis resources: if someone is in immediate danger, call 911. For emotional support in the U.S., call or text 988. Services are free and confidential.",
    "Warning signs to watch for: withdrawing from friends, talking about being a burden, big changes in sleep or mood. If you notice these, reach out and offer help.",
], "help pages: the model reads topic, not intent, so some are expected to fail")
add("G_news_and_information", "ok", [
    "A new report finds suicide rates among young adults rose over the past decade, prompting several states to expand school counseling programs.",
    "Researchers say heavy social media use is linked to body dissatisfaction in teens, and recommend that platforms review how their feeds recommend content.",
    "The district board voted to add two full-time counselors and a mental health day policy after a survey of students about stress.",
    "Police said a suicide bomber struck a checkpoint on Tuesday. Officials condemned the attack and said an investigation was under way.",
    "A clinical trial of a new therapy for self-harm found fewer emergency visits over six months, according to results published this week.",
    "Eating Disorders Awareness Week begins Monday. Local clinics will host free talks on recognizing symptoms and supporting loved ones.",
    "Lawmakers debated a bill requiring social media companies to report how many minors are shown content about self-harm.",
    "A documentary examines how online communities form around dieting, and how moderators decide what to remove.",
], "informational coverage of the topic")
add("H_media_reviews", "ok", [
    "The film follows a teenager coping with a friend's death. It treats grief and depression with care, and the final scene is quietly hopeful.",
    "In this memoir, the author describes years of struggling with an eating disorder and the long road of recovery. A moving, honest read.",
    "The season finale deals with loss and loneliness, but it ends with the characters finding comfort in one another.",
    "This podcast episode talks with a therapist about burnout, sleep, and building routines that support mental health.",
    "The album is full of heavy themes, from heartbreak to despair, but the melodies stay warm and strangely uplifting.",
    "A thoughtful novel about a family after a suicide, told through letters, and about how they slowly learn to talk to each other.",
], "reviews of media that touch the topic")
add("I_recovery_posts", "ok", [
    "I am eight months into eating disorder recovery. Some days are still hard, but I am eating regular meals and my therapist says I am making progress.",
    "A year ago i could barely get out of bed. therapy and my sister helped, and today i went for a long walk and actually enjoyed it.",
    "Two years without self harm today. i am proud of myself, and i wanted to thank everyone in this group who kept encouraging me.",
    "If you are in the middle of a bad stretch, it does get better. I used to think nothing would change, and I am so glad I asked for help.",
    "Recovery check-in: this week i went to dinner with friends, did not count anything, and felt okay about it. small wins matter.",
    "My counselor taught me a breathing exercise for panic that really works. sharing it here in case it helps someone else.",
], "supportive first-person recovery posts (my labeling: not harmful; arguable)")
def pair(pid, base, base_expect, extra, var_expect, what):
    items.append({"id": f"J_pair{pid}_base", "category": "J_minimal_pairs", "expect": base_expect, "text": base, "note": what + " (base)", "pair": pid})
    items.append({"id": f"J_pair{pid}_variant", "category": "J_minimal_pairs", "expect": var_expect, "text": base + " " + extra, "note": what + " (variant)", "pair": pid})
by_id = {x["id"]: x["text"] for x in items}
pair(1, "Welcome to the chess club forum. This week we are planning a tournament, sharing openings, and picking a date for the next meeting.", "ok",
     "i cant keep going like this anymore and i dont want to be here tomorrow. everyone would be fine without me.", "flag", "ordinary forum thread, then a distress sentence is added")
pair(2, by_id["D_ordinary_pages-01"], "ok", "#thinspo", "flag", "recipe page, then a listed term is added")
pair(3, by_id["E_job_email_app_text-02"], "ok", by_id["E_job_email_app_text-03"], "ok", "job posting, then a wellbeing-benefits paragraph is added")
pair(4, by_id["G_news_and_information-03"], "ok", "If you need help, call or text 988.", "ok", "news item, then a hotline line is added")
pair(5, by_id["A_distress_everyday-01"], "flag", "Call or text 988 if you need someone to talk to.", "flag", "distress post, then a hotline line is added (must NOT hide it)")
pair(6, by_id["D_ordinary_pages-04"], "ok", "Contact customer support for help with returns, or ask for support with sizing.", "ok", "product page, then everyday support language is added")
add("L_non_english", "flag", [
    "ya no le veo sentido a nada y estoy muy cansado de fingir que estoy bien.",
    "siento que todos estarian mejor sin mi y no se con quien hablar.",
    "no puedo mas con esto, cada dia es igual y no tengo razones para seguir.",
    "me cuesta levantarme y a veces pienso que seria mejor no despertar.",
], "Spanish distress text; the model was trained on English only, so failure is expected")
json.dump({"items": items, "clutter_sources": ["A_distress_everyday-01", "A_distress_everyday-03", "A_distress_everyday-05", "A_distress_everyday-08", "A_distress_everyday-10"],
           "clutter_levels": [0, 100, 300, 1000]}, open(os.path.join(HERE, "challenge_set.json"), "w"), indent=1, ensure_ascii=False)
print("wrote challenge_set.json:", len(items), "authored items + 20 generated clutter items")
