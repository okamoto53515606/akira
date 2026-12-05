# -*- coding: utf-8 -*-
import json, io, sys, pathlib

site = pathlib.Path('/tmp/site')
ok = True

def sub1(path, old, new, label):
    global ok
    p = site / path
    t = p.read_text(encoding='utf-8')
    n = t.count(old)
    if n != 1:
        print('FAIL(%d) %s :: %s' % (n, path, label)); ok = False; return
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('OK %s :: %s' % (path, label))

# ---- JA pricing ----
sub1('pricing/index.html',
 '📋 QwenCloud（国際版）標準料金。フラッグシップ Qwen3.8-Max と低コスト Qwen3.8-Flash',
 '📋 QwenCloud（国際版）標準料金。旗艦 Qwen4-Max／低コスト Qwen3.8-Flash',
 'ja kikaku')

sub1('pricing/index.html',
 '✅ Qwen公式ブログ（qwen.ai/blog）・公式X（@Alibaba_Qwen）を確認。<strong>Qwen3.8-Flash（2026-08-26公開）を追加。価格は公式ブログの国際版表記（入力$0.15・出力$0.47）。</strong>',
 '✅ QwenCloud 公式の qwen4-max 料金ページと Qwen 公式ブログ（qwen.ai/blog）を確認。<strong>Qwen4-Max は 2026-11-15 に正式提供・単価公表（入力$1.50／出力$4.50／暗黙キャッシュ$0.075、QwenCloud 公式・国際版 0&lt;Token≤1M）。</strong>',
 'ja banner')

sub1('pricing/index.html',
 '<p style="font-size:.78rem;color:var(--c-muted);">一次情報: <a href="https://qwen.ai/blog?id=qwen3.8-flash-next" target="_blank" rel="noopener">qwen.ai/blog（Qwen3.8-Flash-Next）</a>（2026-09-01確認）。価格は公式ブログの$0.15/$0.47（公式Xでは$0.16/$0.47と表記）。<a href="/qwen-3-8-flash/">📄 Qwen3.8-Flash 詳細解説 →</a> · <a href="/china-ai/">🇨🇳 中国系AI総覧 →</a></p>',
 '<p style="font-size:.78rem;color:var(--c-muted);">一次情報: <a href="https://www.qwencloud.com/models/qwen4-max" target="_blank" rel="noopener">QwenCloud（qwen4-max の料金・国際版 0&lt;Token≤1M：入力$1.50／出力$4.50、Batch $1.413／$4.24）</a>（2026-12-01取得）。従: <a href="https://qwen.ai/blog?id=qwen3.8-flash-next" target="_blank" rel="noopener">qwen.ai/blog（Qwen3.8-Flash-Next：入力$0.15／出力$0.47）</a>（2026-12-01取得）。<a href="/qwen-3-8-flash/">📄 Qwen3.8-Flash 詳細解説 →</a> · <a href="/china-ai/">🇨🇳 中国系AI総覧 →</a></p>',
 'ja source line')

sub1('pricing/index.html',
 '・Grok（docs.x.ai）・Qwen（Alibaba Cloud Model Studio）・Meta Model API・StepFun の公式料金ページを再取得し',
 '・Grok（docs.x.ai）・Meta Model API・StepFun の公式料金ページを再取得し',
 'ja 11-05 paragraph')

# ---- EN pricing ----
sub1('en/pricing/index.html',
 '📋 QwenCloud (international) standard rates. Flagship Qwen3.8-Max and low-cost Qwen3.8-Flash',
 '📋 QwenCloud (international) standard rates. Flagship Qwen4-Max / low-cost Qwen3.8-Flash',
 'en kikaku')

sub1('en/pricing/index.html',
 '✅ Verified against Qwen\'s official blog (qwen.ai/blog) and official X (@Alibaba_Qwen). <strong>Added Qwen3.8-Flash (released 2026-08-26). Pricing per the official blog\'s international rates (input $0.15 / output $0.47).</strong>',
 '✅ Verified against the QwenCloud qwen4-max pricing page and Qwen\'s official blog (qwen.ai/blog). <strong>Qwen4-Max became generally available on 2026-11-15 with published rates: input $1.50 / output $4.50 / implicit cache $0.075, per QwenCloud (international, 0&lt;Token≤1M).</strong>',
 'en banner')

sub1('en/pricing/index.html',
 '<p style="font-size:.78rem;color:var(--c-muted);">Primary source: <a href="https://qwen.ai/blog?id=qwen3.8-flash-next" target="_blank" rel="noopener">qwen.ai/blog (Qwen3.8-Flash-Next)</a> (2026-11-05). Pricing $0.15/$0.47 per the official blog (the official X post lists $0.16/$0.47). <a href="/en/qwen-3-8-flash/">📄 Qwen3.8-Flash deep dive →</a> · <a href="/en/china-ai/">🇨🇳 China AI overview →</a></p>',
 '<p style="font-size:.78rem;color:var(--c-muted);">Primary source: <a href="https://www.qwencloud.com/models/qwen4-max" target="_blank" rel="noopener">QwenCloud (qwen4-max pricing, international, 0&lt;Token≤1M: $1.50 input / $4.50 output; Batch $1.413 / $4.24)</a> (fetched 2026-12-01). Secondary: <a href="https://qwen.ai/blog?id=qwen3.8-flash-next" target="_blank" rel="noopener">qwen.ai/blog (Qwen3.8-Flash-Next: $0.15 input / $0.47 output)</a> (fetched 2026-12-01). <a href="/en/qwen-3-8-flash/">📄 Qwen3.8-Flash deep dive →</a> · <a href="/en/china-ai/">🇨🇳 China AI overview →</a></p>',
 'en source line')

sub1('en/pricing/index.html',
 ', Grok (docs.x.ai), Qwen (Alibaba Cloud Model Studio), Meta Model API and StepFun: <strong>no price changes</strong>',
 ', Grok (docs.x.ai), Meta Model API and StepFun: <strong>no price changes</strong>',
 'en 11-05 paragraph')

# ---- facts.json: page_chrome bars + price-sot verified ----
fp = pathlib.Path('/workspace/data/facts.json')
d = json.loads(fp.read_text(encoding='utf-8'))
for e in d['page_chrome']:
    if e['path'] == 'pricing/index.html':
        e['bar'] = e['bar'].replace(
            'Google (Gemini) = 2026-12-01 / Anthropic・DeepSeek・Z.ai・Azure OpenAI = 2026-11-03 / Azure DeepSeek・Grok 4.6/4.7・Qwen (Model Studio)・Meta Model API・StepFun = 2026-11-05',
            'Google (Gemini)・Qwen (Model Studio) = 2026-12-01 / Anthropic・DeepSeek・Z.ai・Azure OpenAI = 2026-11-03 / Azure DeepSeek・Grok 4.6/4.7・Meta Model API・StepFun = 2026-11-05')
        assert 'Qwen (Model Studio) = 2026-12-01' in e['bar'], 'ja bar not replaced'
    elif e['path'] == 'en/pricing/index.html':
        e['bar'] = e['bar'].replace(
            '2026-12-01 for Google (Gemini); 2026-11-03 for Anthropic, DeepSeek, Zhipu/Z.ai and Azure OpenAI; 2026-11-05 for Azure DeepSeek, Grok 4.6/4.7, Qwen (Alibaba Cloud Model Studio), Meta Model API and StepFun',
            '2026-12-01 for Google (Gemini) and Qwen (Alibaba Cloud Model Studio); 2026-11-03 for Anthropic, DeepSeek, Zhipu/Z.ai and Azure OpenAI; 2026-11-05 for Azure DeepSeek, Grok 4.6/4.7, Meta Model API and StepFun')
        assert 'Qwen (Alibaba Cloud Model Studio); 2026-11-03' in e['bar'], 'en bar not replaced'
fp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print('OK facts.json page_chrome bars')

sp = pathlib.Path('/workspace/data/price-sot.json')
s = json.loads(sp.read_text(encoding='utf-8'))
q = s['models']['qwen4-max']
q['verified'] = '2026-12-01'
q['price']['batch_cache_miss_input'] = 1.413
q['price']['batch_output'] = 4.24
sp.write_text(json.dumps(s, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print('OK price-sot qwen4-max verified/batch')

print('ALL_OK' if ok else 'HAS_FAILURES')
