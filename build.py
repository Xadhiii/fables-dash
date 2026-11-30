#!/usr/bin/env python3
"""Fables community dashboard build. Free sources only: DefiLlama + Robinhood Chain public RPC.
Run on a schedule (e.g. GitHub Actions cron every 30-60 min), then publish ./site to Cloudflare Pages.
Unofficial community tool, not Fables-official."""
import json,time,urllib.request as ur,urllib.error,collections,os,datetime
RPC='https://rpc.mainnet.chain.robinhood.com';PM='0x8366a39cc670b4001a1121b8f6a443a643e40951'
SWAP='0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
BT=0.10685  # seconds/block, measured
def get(u):return json.load(ur.urlopen(ur.Request(u,headers={'user-agent':'fables-community-dash'}),timeout=40))
def rpc(m,p):
    for i in range(8):
        try:
            time.sleep(0.5)
            r=ur.Request(RPC,json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(),{'content-type':'application/json','user-agent':'fables-community-dash'})
            return json.load(ur.urlopen(r,timeout=60))
        except urllib.error.HTTPError:time.sleep(4*(i+1))
    raise RuntimeError('rpc rate limited')
cfg=json.load(open(os.path.join(os.path.dirname(__file__),'pools.json')))
T,P=cfg['tokens'],cfg['pools'];rev={v:k for k,v in P.items()}
dec=collections.defaultdict(lambda:18,USDG=6,GHOOD=12,GAIX=12);stab={'USDG','FRXUSD','AUSD','EUSD'}
u=lambda w,o:int(w[o:o+64],16)
def si(w,o):
    v=u(w,o);return v-(1<<256) if v>>255 else v
def legs(m):
    a,b=m.upper().split('/');return (a,b) if int(T[a],16)<int(T[b],16) else (b,a)
# DefiLlama
prot=get('https://api.llama.fi/protocol/fables');dx=get('https://api.llama.fi/summary/dexs/fables');fe=get('https://api.llama.fi/summary/fees/fables')
# swaps, last 24h
bn=int(rpc('eth_blockNumber',[])['result'],16);L=[];st=bn-int(86400/BT);ids=list(P.values())
while st<bn:
    for i in range(0,len(ids),700):
        r=rpc('eth_getLogs',[{"address":PM,"fromBlock":hex(st),"toBlock":hex(min(st+99000,bn)),"topics":[SWAP,ids[i:i+700]]}])
        if 'error' in r:raise RuntimeError(r['error'])
        L+=r['result']
    st+=99001
# ETH price = median implied by ETH/USDG swaps
pr=[]
for x in L:
    if rev[x['topics'][1]]=='ETH/USDG':
        d=x['data'][2:];a0,a1=abs(si(d,0)),abs(si(d,64))
        if a0:pr.append(a1/1e6/(a0/1e18))
pr.sort();ep=pr[len(pr)//2] if pr else None
vol=collections.Counter();fee=collections.Counter();cnt=collections.Counter();trades=[];unp=0
L.sort(key=lambda x:(int(x['blockNumber'],16),int(x['logIndex'],16)),reverse=True)
bts={}
for x in L:
    m=rev[x['topics'][1]];c0,c1=legs(m);d=x['data'][2:];r0,r1,fp=si(d,0),si(d,64),u(d,320)
    a0,a1=abs(r0)/10**dec[c0],abs(r1)/10**dec[c1]
    def usd(c,a):return a if c in stab else a*ep if c=='ETH' and ep else None
    v=usd(c0,a0);v=v if v is not None else usd(c1,a1)
    if v is None:unp+=1;continue
    inc,ina=(c0,a0) if r0<0 else (c1,a1);iu=usd(inc,ina)
    vol[m]+=v;cnt[m]+=1;fee[m]+=(iu if iu is not None else v)*fp/1e6
    if len(trades)<30:
        tk,ra=(c1,r1) if c0 in stab or c0=='ETH' else (c0,r0)
        b=x['blockNumber']
        if b not in bts:bts[b]=int(rpc('eth_getBlockByNumber',[b,False])['result']['timestamp'],16)
        trades.append(dict(t=bts[b],m=m,side=('Buy ' if ra>0 else 'Sell ')+tk,usd=round(v,2),tx=x['transactionHash']))
yl=[p for p in get('https://yields.llama.fi/pools')['data'] if p['project']=='fables']
out=dict(updated=datetime.datetime.utcnow().isoformat()+'Z',
 llama=dict(tvl=prot['currentChainTvls'].get('Robinhood Chain'),staked=prot['currentChainTvls'].get('Robinhood Chain-staking'),
  vol24=dx['total24h'],vol7=dx['total7d'],volAll=dx['totalAllTime'],fee24=fe['total24h'],fee7=fe['total7d'],feeAll=fe['totalAllTime'],
  tvlSeries=[[t['date'],t['totalLiquidityUSD']] for t in prot['tvl']][-90:],volSeries=dx['totalDataChart'][-90:],feeSeries=fe['totalDataChart'][-90:]),
 onchain=dict(window='rolling 24h',eth_price_est=ep,swaps=sum(cnt.values()),unpriced_swaps=unp,volume_usd=round(sum(vol.values())),fees_usd_est=round(sum(fee.values())),
  markets=[dict(m=k,swaps=cnt[k],vol=round(v),fees=round(fee[k])) for k,v in vol.most_common()]),
 trades=trades,pools=sorted([dict(s=p['symbol'],tvl=p['tvlUsd'],apr=p['apy']) for p in yl],key=lambda p:-p['tvl']),
 notes=['Unofficial community dashboard, not affiliated with Fables.','TVL/fees history: DefiLlama. Trades/market volume: Robinhood Chain Swap logs on the Uniswap v4 pool manager, pool IDs from fables.fi/docs/contracts.','ETH-pair USD values use a median ETH price from ETH/USDG swaps (estimate). Fees = swap input x dynamic fee, estimate.'])
os.makedirs('site',exist_ok=True);json.dump(out,open('site/data.json','w'))
print('ok',out['onchain']['volume_usd'],out['onchain']['fees_usd_est'],len(trades))
