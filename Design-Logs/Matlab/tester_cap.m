fname = 'capture5.bin';
vref = 3.30; vcap_scale = 12.0 / 2.79; r_shunt = 0.22;

fid = fopen(fname, 'rb');
assert(fid > 0, 'Could not open capture.bin');

recs = struct([]);
k = 0;
while ~feof(fid)
    magic = fread(fid, 1, 'uint32');
    if isempty(magic) || magic == hex2dec('FFFFFFFF'), break; end

    k = k + 1;
    recs(k).magic           = magic;
    recs(k).stage           = fread(fid, 1, 'uint16');
    recs(k).pulse           = fread(fid, 1, 'uint16');
    recs(k).t_start_ms      = fread(fid, 1, 'uint32');
    recs(k).target_mv       = fread(fid, 1, 'uint16');
    recs(k).vcap_before_adc = fread(fid, 1, 'uint16');
    recs(k).vcap_after_adc  = fread(fid, 1, 'uint16');
    recs(k).pre_us          = fread(fid, 1, 'uint16');
    recs(k).pulse_us        = fread(fid, 1, 'uint16');
    recs(k).n_samples       = fread(fid, 1, 'uint16');
    recs(k).dt_ns           = fread(fid, 1, 'uint32');
    recs(k).raw             = fread(fid, recs(k).n_samples, 'uint16');
end
fclose(fid);
fprintf('Loaded %d chunks from %s\n', numel(recs), fname);

MAGIC_CAL   = hex2dec('43414C31'); % "CAL1"
MAGIC_TUNE  = hex2dec('54554E45'); % "TUNE"
MAGIC_PULSE = hex2dec('50554C53'); % "PULS"

% 1. Print Calibration Metadata
calRec = recs([recs.magic] == MAGIC_CAL);
if ~isempty(calRec)
    m = calRec(1).raw;
    r_shunt = double(m(6)) / 1000;
    fprintf('CAL: Vmax=%.3fV, tau_chg=%dms, tau_dis=%dms, Kp=%.2f, Ki=%.2f, Rshunt=%.3f ohm\n', ...
        m(1)/1000, m(2), m(3), m(4)/100, m(5)/100, r_shunt);
end

% 2. Plot PID Auto-Tune Curves (if present in this run)
tuneRecs = recs([recs.magic] == MAGIC_TUNE);
if ~isempty(tuneRecs)
    figure('Name', 'PID Auto-Tune Step Response'); hold on; grid on;
    for i = 1:numel(tuneRecs)
        r = tuneRecs(i);
        t_s = (0:r.n_samples-1)' * (double(r.dt_ns) * 1e-9);
        v_cap = double(r.raw) * (vref / 4095) * vcap_scale;
        lbl = ternary_str(r.pulse == 1, 'Charge Step', 'Discharge Step');
        plot(t_s, v_cap, '-o', 'DisplayName', lbl);
    end
    xlabel('Time (s)'); ylabel('V_{cap} (V)');
    title('Cap Bank Open-Loop Auto-Tune'); legend show;
end

% 3. Plot All Pulse Stages Aligned to MOSFET Turn-ON (t = 0 us)
pulseRecs = recs([recs.magic] == MAGIC_PULSE);
stages = unique([pulseRecs.stage]);
for s = stages
    figure('Name', sprintf('Stage %d', s)); hold on; grid on;
    sub = pulseRecs([pulseRecs.stage] == s);
    for i = 1:numel(sub)
        r = sub(i);
        t_us   = (0:r.n_samples-1)' * (double(r.dt_ns) / 1000) - double(r.pre_us);
        i_shnt = (double(r.raw) * (vref / 4095)) / r_shunt;
        v_pre  = double(r.vcap_before_adc) * (vref / 4095) * vcap_scale;
        v_end  = double(r.vcap_after_adc)  * (vref / 4095) * vcap_scale;
        plot(t_us, i_shnt, 'DisplayName', ...
            sprintf('P%d @ %dms (%.2fV -> %.2fV)', r.pulse, r.t_start_ms, v_pre, v_end));
    end
    xline(0, '--k', 'Turn-ON');
    xline(double(sub(1).pulse_us), '--r', 'Turn-OFF');
    xlabel('Time Relative to Turn-ON (\mus)'); ylabel('Shunt Current (A)');
    title(sprintf('Stage %d (%d \\mus pulse, dt = %.2f \\mus)', ...
        s, sub(1).pulse_us, double(sub(1).dt_ns)/1000));
    legend show;
end

function out = ternary_str(cond, a, b)
    if cond, out = a; else, out = b; end
end