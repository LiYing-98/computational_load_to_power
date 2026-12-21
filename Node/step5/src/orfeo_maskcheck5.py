"""Independent endpoint quadrature from native knots, without align(), roll() or their grids."""
import numpy as np


def valid_ranges(tracks, cpu, split):
    blocked = []
    if cpu:
        blocked.extend((t+900,t+10800) for t in range(0,86400,10800))
    for times, values in tracks.values():
        if len(times)<2:
            return []
        blocked.extend([(0,times[0]),(times[-1],86400)])
        bad = np.diff(times)>2.+1e-8
        # Either non-finite endpoint invalidates the full adjacent interval.
        valid = np.isfinite(values)
        bad |= ~(valid[:-1] & valid[1:])
        if split:
            bad |= (times[:-1]<43200) & (times[1:]>=43200)
        blocked.extend(zip(times[:-1][bad],times[1:][bad]))
    low = 0
    ranges = []
    for left,right in sorted(blocked):
        if left>low:
            ranges.append((low,left))
        low = max(low,right)
    return ranges


def verify(host,tracks,mask,branch,tables,receipt):
    cpu = mask.startswith('NGC')
    fields = ['N','G']+(['C0','C1'] if cpu else [])+(['Sum'] if mask=='NGCcheck' else [])
    src = {}
    for k in fields:
        t,x = map(np.asarray,tracks[k])
        # Match the UTC acquisition day, independently of the main grid.
        day = (t>=0) & (t<86400)
        src[k] = t[day],x[day]
    ranges = valid_ranges(src,cpu,branch=='split_raw')
    ends = np.asarray(ranges).reshape(-1)
    for w in (60,900):
        # For each channel integrate directly between its own consecutive readings.
        # Introduce the support and time-bin boundaries, never other channel samples.
        count = 86400//w
        boundaries = np.union1d(ends,np.arange(0,86401,w))
        def fragments(knot):
            left,right = knot[:-1],knot[1:]
            good = np.searchsorted(ends,left,side='right')%2==1
            return good,(left[good]//w).astype(int),(right-left)[good]
        _,idx,dt = fragments(boundaries)
        sec = np.bincount(idx,weights=dt,minlength=count)
        use = sec>0
        expected = {}
        for name,(times,values) in src.items():
            if not use.any():
                expected[name] = np.empty(0)
                continue
            knots = np.union1d(boundaries,times)
            keep,idt,dt = fragments(knots)
            readings = np.interp(knots,times,values)
            assert np.isfinite(readings[1:][keep]).all() and np.isfinite(readings[:-1][keep]).all()
            energy = (readings[1:][keep]+readings[:-1][keep])*.5*dt
            expected[name] = np.bincount(idt,weights=energy,minlength=count)[use]/sec[use]
        expected['B'] = expected['N']-expected['G']
        if cpu:
            expected['C'] = expected['C0']+expected['C1']
            expected['R'] = expected['B']-expected['C']
        result = tables[w]
        delta = abs(result.sec.to_numpy()-sec)
        assert delta.max()<1e-7
        row = dict(host_id=host,duration_s=w,method=branch,mask=mask,windows=count,
                   nonempty=int(use.sum()),max_seconds_error=delta.max(),intervals=len(ranges))
        for col,truth in expected.items():
            actual = result[col].to_numpy()
            assert np.isnan(actual[~use]).all()
            error = np.abs(actual[use]-truth)
            assert np.all(error<1e-6),(host,w,col,branch,error.max())
            row['max_'+col+'_error_W'] = error.max() if len(error) else ''
        receipt.append(row)
