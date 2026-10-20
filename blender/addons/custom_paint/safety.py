"""Conservative workload limits for the current Custom Paint engine."""
import math
LIMITS={'Coverage Detail':(64,512),'Viewport Density':(0,16),'Render Density':(0,20),'Smooth Iterations':(0,4),'Curve Detail Level':(1,10),'Contour Resolution':(64,192)}

def bounded(key,value):
    if key in {'Contour Guide','Consistent Screen Strokes','Fill Coverage'}:return bool(value)
    if key in FLOAT_LIMITS:
        lo,hi=FLOAT_LIMITS[key]
        if not isinstance(value,(int,float)) or not math.isfinite(value):return lo
        return max(lo,min(hi,float(value)))
    if key in LIMITS:
        lo,hi=LIMITS[key]
        if not isinstance(value,(int,float)) or not math.isfinite(value):return lo
        return max(lo,min(hi,int(value)))
    return value

FLOAT_LIMITS={'Feature Fit':(0.,1.),'Oil Edge Firmness':(0.,1.),'Spill Balance':(0.,1.),'Min Stroke Length':(0.,4.),'Max Stroke Length':(0.,4.),'Min Stroke Width':(0.,10.),'Max Stroke Width':(0.,10.),'Contour Strength':(0.,1.),'Contour Radius':(.005,.3),'Surface Flow':(0.,1.),'Contour Clearance':(0.,.05),'Contour Avoidance':(0.,1.)}

def validate(key,value):
    if key in {'Contour Guide','Consistent Screen Strokes','Fill Coverage'} and not isinstance(value,bool):raise ValueError(key+' must be a boolean')
    if key in FLOAT_LIMITS:
        lo,hi=FLOAT_LIMITS[key]
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not lo<=value<=hi:raise ValueError('%s must be between %s and %s'%(key,lo,hi))
    if isinstance(value,(float,int)) and not math.isfinite(value):raise ValueError('Paint values must be finite')
    if isinstance(value,(list,tuple)) and any(not math.isfinite(v) for v in value):raise ValueError('Paint values must be finite')
    if key in LIMITS:
        lo,hi=LIMITS[key]
        if not isinstance(value,int) or isinstance(value,bool) or not lo<=value<=hi:
            raise ValueError('%s must be an integer between %s and %s'%(key,lo,hi))
