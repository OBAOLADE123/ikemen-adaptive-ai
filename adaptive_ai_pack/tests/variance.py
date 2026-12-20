import sim, evaluate, statistics
L=sim.make_lua()
res=[]
for seed in range(1,7):
    b=evaluate.new_brain(L,"",seed=seed*13)
    for rep in range(6): evaluate.play(L,b,evaluate.KINDS,12,3000+rep*100+seed)
    res.append(evaluate.play(L,b,["spam_heavy"],16,9000+seed*50))
    print("brain",seed,"trained win rate vs spam_heavy: %d%%"%(res[-1]*100),flush=True)
print("mean %d%%  min %d%%  max %d%%"%(100*statistics.mean(res),100*min(res),100*max(res)))
