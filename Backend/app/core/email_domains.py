# Public and disposable email providers. Nobody owns these as a company, so they
# cannot be used to sign one up. Add new providers here.
# Gmail is the exception: it may sign up, as a private one-person company.

PUBLIC_DOMAINS = frozenset("""
    googlemail.com

    yahoo.com yahoo.co.in yahoo.in yahoo.co.uk yahoo.co.jp yahoo.co.id
    yahoo.ca yahoo.com.au yahoo.com.br yahoo.com.ar yahoo.com.mx yahoo.com.sg
    yahoo.com.ph yahoo.com.hk yahoo.com.tw yahoo.fr yahoo.de yahoo.es yahoo.it
    ymail.com rocketmail.com myyahoo.com

    outlook.com outlook.in hotmail.com hotmail.co.uk hotmail.fr hotmail.de
    hotmail.es hotmail.it live.com live.in live.co.uk live.fr msn.com passport.com

    icloud.com me.com mac.com

    aol.com aim.com

    proton.me protonmail.com protonmail.ch pm.me tutanota.com tutamail.com
    tuta.io hushmail.com

    rediffmail.com rediff.com

    zoho.com zohomail.com zohomail.in mail.com email.com usa.com gmx.com gmx.de
    gmx.net web.de yandex.com yandex.ru mail.ru inbox.ru list.ru bk.ru qq.com
    163.com 126.com sina.com naver.com daum.net fastmail.com

    mailinator.com guerrillamail.com 10minutemail.com temp-mail.org yopmail.com
    trashmail.com sharklasers.com getnada.com
""".split())


def is_public_domain(domain):
    # "yahoo.com." is the same mailbox as "yahoo.com", so ignore the final dot.
    return domain.strip().rstrip(".").lower() in PUBLIC_DOMAINS
