"""Download JoSAA opening/closing ranks (official archive) for given year+round to CSV."""
import re, requests, sys, html, csv
URL="https://josaa.admissions.nic.in/applicant/seatmatrix/openingclosingrankarchieve.aspx"
P="ctl00$ContentPlaceHolder1$"
def hidden(t): return dict(re.findall(r'<input type="hidden" name="(__[A-Z]+)" id="[^"]*" value="([^"]*)"',t))
def fetch(year, rnd):
    s=requests.Session(); s.headers['User-Agent']='Mozilla/5.0 (educational project)'
    t=s.get(URL,timeout=60).text; form={}
    for f,v in [('ddlYear',year),('ddlroundno',rnd),('ddlInstype','ALL'),('ddlInstitute','ALL'),('ddlBranch','ALL'),('ddlSeatType','ALL')]:
        form[P+f]=v; d=hidden(t); d.update(form); d['__EVENTTARGET']=P+f; d['__EVENTARGUMENT']=''
        t=s.post(URL,data=d,timeout=180).text
    d=hidden(t); d.update(form); d['__EVENTTARGET']=''; d['__EVENTARGUMENT']=''; d[P+'btnSubmit']='Submit'
    t=s.post(URL,data=d,timeout=300).text
    tbl=re.search(r'<table[^>]*id="ctl00_ContentPlaceHolder1_GridView1".*?</table>',t,re.S)
    rows=[]
    for tr in re.findall(r'<tr.*?</tr>',tbl.group(0),re.S):
        cells=[html.unescape(re.sub(r'<[^>]+>','',c)).strip() for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>',tr,re.S)]
        rows.append(cells)
    return rows
if __name__=='__main__':
    y,r,out=sys.argv[1:4]
    rows=fetch(y,r)
    with open(out,'w',newline='') as f: csv.writer(f).writerows(rows)
    print(out,len(rows)-1,'rows',rows[0])
