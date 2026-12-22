-- SATrack
-- 06_seed_reference.sql: channels, courses and SAT question types
use satrack;

insert into channels (channel_name, channel_type) values
  ('Facebook Ads', 'paid'),
  ('TikTok Ads', 'paid'),
  ('Fanpage post', 'organic'),
  ('Tutor''s personal post', 'organic'),
  ('Referral', 'referral');

insert into courses (course_name, level) values
  ('SAT Foundation', 'foundation'),
  ('SAT 1400+', 'advanced'),
  ('SAT Math', 'all levels'),
  ('SAT Private', 'all levels');

insert into question_types (section, type_name, category) values
  ('rw', 'Words in Context', 'single'),
  ('rw', 'Text Structure and Purpose', 'single'),
  ('rw', 'Cross-Text Connections', 'single'),
  ('rw', 'Central Ideas and Details', 'single'),
  ('rw', 'Command of Evidence', 'single'),
  ('rw', 'Inferences', 'single'),
  ('rw', 'Boundaries', 'single'),
  ('rw', 'Form, Structure, and Sense', 'single'),
  ('rw', 'Rhetorical Synthesis', 'single'),
  ('rw', 'Transitions', 'single'),
  ('rw', 'Reading 5-9', 'group'),
  ('rw', 'COE + INFER', 'group'),
  ('rw', 'Writing', 'group'),
  ('math', 'Linear equations in one variable', 'single'),
  ('math', 'Linear functions', 'single'),
  ('math', 'Linear equations in two variables', 'single'),
  ('math', 'Systems of two linear equations', 'single'),
  ('math', 'Linear inequalities', 'single'),
  ('math', 'Equivalent expressions', 'single'),
  ('math', 'Nonlinear equations and systems', 'single'),
  ('math', 'Nonlinear functions', 'single'),
  ('math', 'Ratios, rates and units', 'single'),
  ('math', 'Percentages', 'single'),
  ('math', 'One-variable data', 'single'),
  ('math', 'Two-variable data', 'single'),
  ('math', 'Probability', 'single'),
  ('math', 'Sample statistics and margin of error', 'single'),
  ('math', 'Evaluating statistical claims', 'single'),
  ('math', 'Area and volume', 'single'),
  ('math', 'Lines, angles, and triangles', 'single'),
  ('math', 'Right triangles and trigonometry', 'single'),
  ('math', 'Circles', 'single');
