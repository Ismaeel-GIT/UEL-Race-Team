import socket
import sys
import getopt
import os
import time
import math

# ================= SNAKEOIL LIBRARY SETUP =================
PI= 3.14159265359
data_size = 2**17

ophelp=  'Options:\n'
ophelp+= ' --host, -H <host>    TORCS server host. [localhost]\n'
ophelp+= ' --port, -p <port>    TORCS port. [3001]\n'
ophelp+= ' --id, -i <id>        ID for server. [SCR]\n'
ophelp+= ' --steps, -m <#>      Maximum simulation steps. 1 sec ~ 50 steps. [100000]\n'
ophelp+= ' --episodes, -e <#>   Maximum learning episodes. [1]\n'
ophelp+= ' --track, -t <track>  Your name for this track. Used for learning. [unknown]\n'
ophelp+= ' --stage, -s <#>      0=warm up, 1=qualifying, 2=race, 3=unknown. [3]\n'
ophelp+= ' --debug, -d          Output full telemetry.\n'
ophelp+= ' --help, -h           Show this help.\n'
ophelp+= ' --version, -v        Show current version.'
usage= 'Usage: %s [ophelp [optargs]] \n' % sys.argv[0]
usage= usage + ophelp
version= "20130505-2"

def clip(v,lo,hi):
    if v<lo: return lo
    elif v>hi: return hi
    else: return v

class Client():
    def __init__(self,H=None,p=None,i=None,e=None,t=None,s=None,d=None,vision=False):
        self.vision = vision
        self.host= 'localhost'
        self.port= 3001
        self.sid= 'SCR'
        self.maxEpisodes=1
        self.trackname= 'unknown'
        self.stage= 3
        self.debug= False
        self.maxSteps= 100000
        self.parse_the_command_line()
        if H: self.host= H
        if p: self.port= p
        if i: self.sid= i
        if e: self.maxEpisodes= e
        if t: self.trackname= t
        if s: self.stage= s
        if d: self.debug= d
        self.S= ServerState()
        self.R= DriverAction()
        self.setup_connection()

    def setup_connection(self):
        try:
            self.so= socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        except socket.error as emsg:
            print('Error: Could not create socket...')
            sys.exit(-1)
        self.so.settimeout(1)
        n_fail = 5
        while True:
            a= "-45 -19 -12 -7 -4 -2.5 -1.7 -1 -.5 0 .5 1 1.7 2.5 4 7 12 19 45"
            initmsg='%s(init %s)' % (self.sid,a)
            try:
                self.so.sendto(initmsg.encode(), (self.host, self.port))
            except socket.error as emsg:
                sys.exit(-1)
            sockdata= str()
            try:
                sockdata,addr= self.so.recvfrom(data_size)
                sockdata = sockdata.decode('utf-8')
            except socket.error as emsg:
                print("Waiting for server on %d............" % self.port)
                if n_fail < 0:
                    print("relaunch torcs")
                    os.system('pkill torcs')
                    time.sleep(1.0)
                    if self.vision is False:
                        os.system('torcs -nofuel -nodamage -nolaptime &')
                    else:
                        os.system('torcs -nofuel -nodamage -nolaptime -vision &')
                    time.sleep(1.0)
                    os.system('sh autostart.sh')
                    n_fail = 5
                n_fail -= 1
            identify = '***identified***'
            if identify in sockdata:
                print("Client connected on %d.............." % self.port)
                break

    def parse_the_command_line(self):
        try:
            (opts, args) = getopt.getopt(sys.argv[1:], 'H:p:i:m:e:t:s:dhv',
                       ['host=','port=','id=','steps=',
                        'episodes=','track=','stage=',
                        'debug','help','version'])
        except getopt.error as why:
            print('getopt error: %s\n%s' % (why, usage))
            sys.exit(-1)
        try:
            for opt in opts:
                if opt[0] == '-h' or opt[0] == '--help':
                    print(usage)
                    sys.exit(0)
                if opt[0] == '-d' or opt[0] == '--debug':
                    self.debug= True
                if opt[0] == '-H' or opt[0] == '--host':
                    self.host= opt[1]
                if opt[0] == '-i' or opt[0] == '--id':
                    self.sid= opt[1]
                if opt[0] == '-t' or opt[0] == '--track':
                    self.trackname= opt[1]
                if opt[0] == '-s' or opt[0] == '--stage':
                    self.stage= int(opt[1])
                if opt[0] == '-p' or opt[0] == '--port':
                    self.port= int(opt[1])
                if opt[0] == '-e' or opt[0] == '--episodes':
                    self.maxEpisodes= int(opt[1])
                if opt[0] == '-m' or opt[0] == '--steps':
                    self.maxSteps= int(opt[1])
                if opt[0] == '-v' or opt[0] == '--version':
                    print('%s %s' % (sys.argv[0], version))
                    sys.exit(0)
        except ValueError as why:
            print('Bad parameter \'%s\' for option %s: %s\n%s' % (
                                       opt[1], opt[0], why, usage))
            sys.exit(-1)
        if len(args) > 0:
            print('Superflous input? %s\n%s' % (', '.join(args), usage))
            sys.exit(-1)

    def get_servers_input(self):
        if not self.so: return
        sockdata= str()
        while True:
            try:
                sockdata,addr= self.so.recvfrom(data_size)
                sockdata = sockdata.decode('utf-8')
            except socket.error as emsg:
                print('.', end=' ')
            if '***identified***' in sockdata:
                print("Client connected on %d.............." % self.port)
                continue
            elif '***shutdown***' in sockdata:
                print((("Server has stopped the race on %d. "+
                        "You were in %d place.") %
                        (self.port,self.S.d['racePos'])))
                self.shutdown()
                return
            elif '***restart***' in sockdata:
                print("Server has restarted the race on %d." % self.port)
                self.shutdown()
                return
            elif not sockdata:
                continue
            else:
                self.S.parse_server_str(sockdata)
                break

    def respond_to_server(self):
        if not self.so: return
        try:
            message = repr(self.R)
            self.so.sendto(message.encode(), (self.host, self.port))
        except socket.error as emsg:
            print("Error sending to server: %s Message %s" % (emsg[1],str(emsg[0])))
            sys.exit(-1)

    def shutdown(self):
        if not self.so: return
        print(("Race terminated or %d steps elapsed. Shutting down %d."
               % (self.maxSteps,self.port)))
        self.so.close()
        self.so = None

class ServerState():
    def __init__(self):
        self.servstr= str()
        self.d= dict()

    def parse_server_str(self, server_string):
        self.servstr= server_string.strip()[:-1]
        sslisted= self.servstr.strip().lstrip('(').rstrip(')').split(')(')
        for i in sslisted:
            w= i.split(' ')
            self.d[w[0]]= destringify(w[1:])

    def __repr__(self):
        return self.fancyout()

    def fancyout(self):
        out= str()
        sensors= [
        'gear', 'rpm', 'damage', 'trackPos', 'angle', 'speedX', 'opponents',
        'stucktimer', 'fuel', 'distRaced', 'distFromStart', 'wheelSpinVel', 
        'z', 'speedZ', 'speedY', 'targetSpeed', 'skid', 'slip', 'track'
        ]
        
        for k in sensors:
            if k not in self.d:
                out+= "%s: N/A\n" % k
                continue
            if type(self.d[k]) is list: 
                if k == 'track': 
                    strout= str()
                    raw_tsens= ['%.1f'%x for x in self.d['track']]
                    strout+= ' '.join(raw_tsens[:9])+'_'+raw_tsens[9]+'_'+' '.join(raw_tsens[10:])
                elif k == 'opponents': 
                    strout= str()
                    for osensor in self.d['opponents']:
                        if   osensor >190: oc= '_'
                        elif osensor > 90: oc= '.'
                        elif osensor > 39: oc= chr(int(osensor/2)+97-19)
                        elif osensor > 13: oc= chr(int(osensor)+65-13)
                        elif osensor >  3: oc= chr(int(osensor)+48-3)
                        else: oc= '?'
                        strout+= oc
                    strout= ' -> '+strout[:18] + ' ' + strout[18:]+' <-'
                else:
                    strlist= [str(i) for i in self.d[k]]
                    strout= ', '.join(strlist)
            else:
                strout= str(self.d[k])
            out+= "%s: %s\n" % (k,strout)
        return out

class DriverAction():
    def __init__(self):
       self.actionstr= str()
       self.d= { 'accel':0.2, 'brake':0, 'clutch':0, 'gear':1, 'steer':0, 'focus':[-90,-45,0,45,90], 'meta':0 }

    def clip_to_limits(self):
        self.d['steer']= clip(self.d['steer'], -1, 1)
        self.d['brake']= clip(self.d['brake'], 0, 1)
        self.d['accel']= clip(self.d['accel'], 0, 1)
        self.d['clutch']= clip(self.d['clutch'], 0, 1)
        if self.d['gear'] not in [-1, 0, 1, 2, 3, 4, 5, 6]:
            self.d['gear']= 0
        if self.d['meta'] not in [0,1]:
            self.d['meta']= 0
        if type(self.d['focus']) is not list or min(self.d['focus'])<-180 or max(self.d['focus'])>180:
            self.d['focus']= 0

    def __repr__(self):
        self.clip_to_limits()
        out= str()
        for k in self.d:
            out+= '('+k+' '
            v= self.d[k]
            if not type(v) is list:
                out+= '%.3f' % v
            else:
                out+= ' '.join([str(x) for x in v])
            out+= ')'
        return out

    def fancyout(self):
        out= str()
        od= self.d.copy()
        for k in sorted(od):
            strout= str(od[k])
            out+= "%s: %s\n" % (k,strout)
        return out

def destringify(s):
    if not s: return s
    if type(s) is str:
        try:
            return float(s)
        except ValueError:
            return s
    elif type(s) is list:
        if len(s) < 2:
            return destringify(s[0])
        else:
            return [destringify(i) for i in s]

# ================= ADVANCED DRIVE LOGIC =================

def get_target_speed(S):
    track = S.get('track', [200.0]*19)
    z = S.get('z', 0.0)              
    speedZ = S.get('speedZ', 0.0)    
    distFromStart = S.get('distFromStart', 0.0)
    
    # Calculate base target speed using average forward track visibility
    forward_view = track[7:12]
    avg_forward_dist = sum(forward_view) / len(forward_view)
    target = 60 + (avg_forward_dist * 2.4)
    
    # Anticipate bridge segment (Distance 1200-1500)
    if (1200 < distFromStart < 1500) and z > 2.0:
        target = min(target, 75.0) 
        
    # Navigate drop segment (Distance 2300-2600)
    if (2300 < distFromStart < 2600) and speedZ < -1.0:
        target = min(target, 55.0)

    # Prepare for final hairpin turn (Distance 3050-3400)
    # Adjust target speed downward to maintain optimal line
    if 3050 < distFromStart < 3400:
        target = min(target, 65.0)
        
    return min(550.0, target)

def recover_from_stuck(c):
    """
    Detects if the vehicle is immobilized against an obstacle 
    or oriented in the incorrect direction.
    """
    S = c.S.d
    R = c.R.d
    
    angle = S.get('angle', 0)
    trackPos = S.get('trackPos', 0)
    speed = S.get('speedX', 0)
    front = S.get('track', [200]*19)[9]

    # Evaluate stuck conditions based on speed and track proximity
    is_stuck = (abs(speed) < 5 and c.R.d['accel'] > 0.1) or (front < -0.1)

    if is_stuck:
        c.stuck_counter = getattr(c, 'stuck_counter', 0) + 1
    else:
        c.stuck_counter = 0

    # Execute recovery maneuver (reverse and turn)
    if c.stuck_counter > 50: 
        R['gear'] = -1
        R['accel'] = 1.0
        R['brake'] = 0.0
        R['steer'] = -1.0 if trackPos > 0 else 1.0
        return True 

    # Evaluate wrong-way orientation
    if abs(angle) > 1.57:
        R['gear'] = 1
        R['steer'] = -1.0 if angle > 0 else 1.0
        R['accel'] = 0.3
        R['brake'] = 0.0
        return True

    return False

def compute_controls_smart(c):
    S = c.S.d
    R = c.R.d
    if not S: return

    if recover_from_stuck(c):
        return

    track = S.get('track', [200.0]*19)
    speed = S.get('speedX', 0.0)
    speedZ = S.get('speedZ', 0.0)
    angle = S.get('angle', 0.0)
    trackPos = S.get('trackPos', 0.0)
    distFromStart = S.get('distFromStart', 0.0)
    rpm = S.get('rpm', 0)

    # Calculate steering vector based on optimal track trajectory
    max_dist = -1
    target_idx = 9
    for i in range(19):
        if track[i] > max_dist:
            max_dist = track[i]
            target_idx = i
            
    target_angle = (target_idx - 9) * 5 * (3.14159 / 180.0)
    steer_error = angle - target_angle
    centering = trackPos * 0.6 
    
    R['steer'] = (steer_error * 1.5) - centering
    R['steer'] = clip(R['steer'], -1, 1)

    # Manage gear shifting
    if R['gear'] not in [-1, 0]:
        if rpm > 9000: R['gear'] += 1
        elif rpm < 4500 and R['gear'] > 1: R['gear'] -= 1
    if R['gear'] < 1: R['gear'] = 1
    if R['gear'] > 6: R['gear'] = 6

    # Speed and braking control
    target_speed = get_target_speed(S)
    
    if speed < target_speed:
        R['accel'] = 1.0
        R['brake'] = 0.0
        wsv = S.get('wheelSpinVel', [0,0,0,0])
        if (abs(wsv[2]) + abs(wsv[3])) > 5.0:
            R['accel'] = 0.4
    else:
        R['accel'] = 0.0
        over_speed = speed - target_speed
        
        # Apply dynamic braking parameters
        is_dropping = (2300 < distFromStart < 2600) and speedZ < -0.5
        is_final_hairpin = (3050 < distFromStart < 3400)
        
        if is_dropping:
            max_brake = 0.5 
        elif is_final_hairpin:
            max_brake = 1.0 # Ensure full braking capability for tight turns
        else:
            max_brake = 0.8
            
        R['brake'] = clip(over_speed / 15.0, 0, max_brake) 

    return

# ================= MAIN DRIVE FUNCTION =================
def drive_modular(c):
    compute_controls_smart(c)

# ================= MAIN LOOP =================
if __name__ == "__main__":
    C = Client(p=3001)
    
    log_interval = 50 
    
    for step in range(C.maxSteps, 0, -1):
        C.get_servers_input()
        drive_modular(C)
        C.respond_to_server()
        
        if C.debug and (step % log_interval == 0):
            S = C.S.d
            R = C.R.d
            dist = S.get('distFromStart', 0.0)
            trk_pos = S.get('trackPos', 0.0)
            angle = S.get('angle', 0.0)
            spd_x = S.get('speedX', 0.0) * 3.6 
            rpm = S.get('rpm', 0.0)
            fuel = S.get('fuel', 0.0)
            track_sensors = S.get('track', [200.0]*19)
            front_dist = track_sensors[9] if isinstance(track_sensors, list) else 200.0
            steer = R.get('steer', 0.0)
            accel = R.get('accel', 0.0)
            brake = R.get('brake', 0.0)
            gear = R.get('gear', 0)

            t_core = f"Dist:{dist:.1f} | Pos:{trk_pos:.2f} | Ang:{angle:.3f} | Spd:{spd_x:.1f}"
            t_act = f"St:{steer:.3f} | Ac:{accel:.2f} | Br:{brake:.2f} | Gr:{gear}"
            
            print(f"{t_core} || {t_act}")
            
    C.shutdown()