"""Localise the canonical teaser shell without introducing a second layout."""
from html import escape
from html.parser import HTMLParser

ZH = {
'Project Willow · Example teaser':'柳树项目 · 项目简介示例',
'An example teaser for a fictional business sale on Easy Deal.':'Easy Deal 项目简介示例，所涉企业及资料均为虚构。',
'Easy Deal navigation':'平台导航','← Back to Easy Deal':'← 返回 Easy Deal','Chinese edition →':'英文版 →',
'Example teaser · fictional company':'项目简介示例 · 虚构企业','Project Willow':'柳树项目',
'A teaser is the first page a buyer sees. It describes the business without naming it. Buyers who are interested sign a confidentiality agreement before they see more.':
    '项目简介是买方最先看到的一页资料：介绍企业情况，但不透露企业名称。有兴趣的买方签署保密协议后，才能看到更多资料。',
'Print or save':'打印或保存','Copy text':'复制正文','Teaser':'项目简介',
'Confidential · anonymous teaser':'保密 · 匿名项目简介','Fictional example':'虚构示例','Loading the teaser…':'正在加载项目简介……',
'What happens next':'接下来的步骤',
'An interested buyer signs a confidentiality agreement.':'有兴趣的买方签署保密协议。',
'The buyer receives the information memorandum with full details.':'买方收到载有详细资料的信息备忘录。',
'A buyer who wants to go ahead sends a letter of intent.':'决定继续推进的买方提交收购意向书。',
'See the example documents →':'查看文件示例 →','Browse businesses for sale →':'浏览在售企业 →',
'Fictional example. Not an offer, recommendation, valuation or guarantee.':'虚构示例，不构成要约、投资建议、估值意见或任何保证。',
}

class ChineseShell(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.output = []
    def handle_decl(self, decl):
        self.output.append('<!' + decl + '>')
    def handle_starttag(self, tag, attrs):
        translated = []
        for key, value in attrs:
            if value is None:
                translated.append(key); continue
            if key == 'lang': value = 'zh-CN'
            elif key in ('aria-label', 'content') and value in ZH: value = ZH[value]
            elif key == 'href' and value.startswith('/en/'): value = value.replace('/en/', '/zh/', 1)
            elif key == 'href' and value == '/zh/teaser-demo/': value = '/en/teaser-demo/'
            translated.append(f'{key}="{escape(value, quote=True)}"')
        self.output.append('<' + tag + (' ' if translated else '') + ' '.join(translated) + '>')
    def handle_endtag(self, tag): self.output.append('</' + tag + '>')
    def handle_data(self, data):
        text = data.strip()
        if text.isdigit():
            self.output.append(text); return
        if not text:
            self.output.append(data); return
        if text not in ZH:
            raise ValueError(f'Missing Chinese teaser shell translation: {text}')
        self.output.append(escape(ZH[text]))


def chinese_shell(html):
    parser = ChineseShell(); parser.feed(html)
    return ''.join(parser.output)
