
#include <Arduino.h>
#include <stdlib.h>
#include <errno.h>
#include <string.h>
char line[100]; uint8_t used=0; bool overflow=false;
long values[8];
bool number(const char *s,long &v) {
  if (!s || !*s) return false;
  const char *p=s; if (*p=='-') ++p;
  if (!*p) return false;
  for (;*p;++p) if (*p<'0'||*p>'9') return false;
  char *end; errno=0; v=strtol(s,&end,10); return !errno && *end==0;
}
void parse() {
  char *p=line; char *comma=strchr(p,','); if(!comma){Serial.println(F("ERR1,FORMAT"));return;}
  *comma=0; char *next=comma+1;
  if(!strcmp(p,"PING1")) {
    long n; if(number(next,n)&&n>0){Serial.print(F("PONG1,"));Serial.println(n);}else Serial.println(F("ERR1,PING"));return;
  }
  bool cm=!strcmp(p,"CM1");
  if(!cm && strcmp(p,"VIS1")){Serial.println(F("ERR1,TYPE"));return;}
  for(byte i=0;i<8;i++) {
    comma=strchr(next,','); if((i<7&&!comma)||(i==7&&comma)){Serial.println(F("ERR1,FORMAT"));return;}
    if(comma)*comma=0;
    if(!number(next,values[i])){Serial.println(F("ERR1,NUMBER"));return;}
    if(comma)next=comma+1;
  }
  long *v=values;
  if(v[0]<1||v[1]<0||v[1]>2||v[6]<1||v[7]<1||v[2]<0||v[3]<0||v[5]<0||v[5]>1000 || (cm ? (v[6]>100000||v[7]>100000||v[2]>v[6]||v[3]>v[7]||v[4]!=-1) : (v[6]>32767||v[7]>32767||v[2]>=v[6]*10L||v[3]>=v[7]*10L||v[4]<-1||v[4]>=1800))){Serial.println(F("ERR1,RANGE"));return;}
  if(cm)Serial.print(F("ACKCM1"));else Serial.print(F("ACK1")); for(byte i=0;i<8;i++){Serial.print(',');Serial.print(v[i]);} Serial.println();
}
void setup(){Serial.begin(115200);Serial.println(F("READY1"));}
void loop(){while(Serial.available()){
  char c=Serial.read(); if(c=='\r')continue;
  if(c=='\n'){if(overflow)Serial.println(F("ERR1,LENGTH"));else if(used){line[used]=0;parse();}used=0;overflow=false;}
  else if(!overflow){if(used<sizeof(line)-1)line[used++]=c;else overflow=true;}
}}
