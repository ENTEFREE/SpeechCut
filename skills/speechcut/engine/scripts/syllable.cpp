/*
 Time-domain, stereo-linked speech compression. Each output sample is taken from native
 PCM or a crossfade of two sections at their native pitch. Source time comes from the
 same monotonically increasing presentation clock used when remuxing the video frames.
*/
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <algorithm>
#include <cstring>
#include <vector>
using namespace std;
static inline double sq(double x) {return x*x;}
constexpr int H=648,D=4; // 13.5 ms, a little more than one cycle of a deep voice
struct Pair {float l,r;};
static double quality(const float *x,const float *y,int len,int inc) {
 double a=0,b=0,c=0;
 for(int i=0;i<len;i+=inc){a+=x[i]*x[i];b+=y[i]*y[i];c+=x[i]*y[i];}
 return (2*c+1e-11)/(a+b+1e-11);
}
extern "C" int adapt(const Pair* z, int frames,const int64_t* ticks, Pair* out, double* meta) {
 int n=frames*1600,m=ticks[frames];int extra=5000;
 vector<Pair> src(n+extra);memcpy(src.data(),z,n*sizeof(Pair));
 vector<float> mono(n+extra),lo((n+extra)/D); 
 for(int i=0;i<n;i++)mono[i]=.5f*(src[i].l+src[i].r);
 for(int i=1;i<=n/D;i++){
  int k=i*D;
  lo[i]=(.25f*mono[k]+.21875f*(mono[k-1]+mono[k+1])+.125f*(mono[k-2]+mono[k+2])+.03125f*(mono[k-3]+mono[k+3]));
 }
 double blend[H];
 for(int i=0;i<H;i++)blend[i]=.5-.5*cos(M_PI*(i+.5)/H);
 int j=0,base=0,row=0;
 for(int p=0;p<m;p+=H){
  const int t=p+H/2;
  while(j<frames-1&&ticks[j+1]<=t)++j;
  double target=(j+(t-ticks[j])/double(ticks[j+1]-ticks[j]))*1600.-H/2;
  double lag=target-base;
  int best=0;
  // A highly correlated natural continuation is retained until an opportunity to
  // skip a whole period. Increase the pressure as the temporal error grows.
  auto penalty=[&](int k){
   double off=(k-lag)/480.;
   return off*off*(.58+.68*off*off) + (k>0?.014:0.);
  };
  if(p>0&&lag>106){
   int start=max(100,int(lag)-490),stop=min(1184,int(lag)+477);
   if(start>stop)return -1;
   int x0=(base+D/2)/D;
   int coarse=0;double score=1.-penalty(0);
   for(int k=(start+D-1)/D;k<=stop/D;k++){
    double r=quality(lo.data()+x0,lo.data()+x0+k,H/D,1)-penalty(k*D);
    if(r>score){score=r;coarse=k*D;}
   }
   if(coarse){
    double peak=1.-penalty(0);
    for(int k=max(85,coarse-6);k<=coarse+6;k++){
     double r=quality(mono.data()+base,mono.data()+base+k,H,1)-penalty(k);
     if(r>peak){peak=r;best=k;}
    }
   }
  }
  if(base+best+H>n+extra)return -2;
  const Pair* u=src.data()+base;
  const Pair* v=src.data()+base+best;
  int nb=min(H,m-p);
  double q=best==0?1.:quality(mono.data()+base,mono.data()+base+best,H,1);
  if(best==0){
   memcpy(out+p,u,nb*sizeof(Pair));
  }else{
   // Energy compensation only on the center of a splice for noisy, uncorrelated sounds.
   double damp=.88*clamp(1.-q,0.,1.);
   for(int i=0;i<nb;i++){
    double b=blend[i],a=1-b;
    double norm=1./sqrt(1.-2*a*b*damp);
    out[p+i]={(float)((a*u[i].l+b*v[i].l)*norm),(float)((a*u[i].r+b*v[i].r)*norm)};
   }
  }
  meta[row*6]=p;meta[row*6+1]=base;meta[row*6+2]=target;meta[row*6+3]=best;meta[row*6+4]=base+best-target;meta[row*6+5]=q;
  row++;base+=H+best;
 }
 return row;
}
